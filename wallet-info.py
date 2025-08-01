import argparse
import csv
import os
from abc import ABC, abstractmethod
from dataclasses import dataclass

import requests

MORALIS_API = os.getenv("MORALIS_API")


@dataclass
class WalletInfo:
    address: str
    chain: str
    balance: float
    symbol: str


class Chain(ABC):

    def __init__(self): ...

    @property
    @abstractmethod
    def name(self) -> str: ...

    @abstractmethod
    def get_basic_info(self, address: str) -> WalletInfo | None:
        """Info that should be consistently available across all chains"""
        ...

    def get_detailed_info_schema(self) -> list | None:
        """Get the CSV header defining the schema for this chain"""
        return None

    def get_detailed_info(self, address: str) -> list | None:
        """Get the rows for the chain specific data according to get_detailed_info_schema"""
        return None


class BTCChain(Chain):

    def __init__(self):
        super().__init__()

    @property
    def name(self):
        return "BTC"

    def get_basic_info(self, address: str):
        url = f"https://blockstream.info/api/address/{address}"
        response = requests.get(url)
        if response.status_code == 200:
            try:
                data = response.json()
                funded = data["chain_stats"]["funded_txo_sum"]
                spent = data["chain_stats"]["spent_txo_sum"]
                balance_sats = funded - spent
                balance_btc = balance_sats / 1e8
                return WalletInfo(
                    address=address, chain=self.name, balance=balance_btc, symbol="BTC"
                )
            except Exception as e:
                print(f"Error reading balance for {address}", e)
        return None


class EVMChain(Chain):

    def __init__(
        self, chain: str, chain_query: str, symbol: str, conversion_factor: float
    ):
        super().__init__()
        self._chain = chain
        self._chain_query = chain_query
        self.symbol = symbol
        self.conversion_factor = conversion_factor

    @property
    def name(self):
        return self._chain

    def get_basic_info(self, address: str):
        url = f"https://deep-index.moralis.io/api/v2.2/{address}/balance?chain={self._chain_query}"
        headers = {"accept": "application/json", "X-API-Key": MORALIS_API}

        response = requests.get(url, headers=headers)

        if response.status_code == 200:
            try:
                data = response.json()
                balance_base = int(data["balance"])
                if balance_base == 0:
                    return None
                balance_cur = balance_base / self.conversion_factor
                return WalletInfo(
                    address=address,
                    chain=self._chain,
                    balance=balance_cur,
                    symbol=self.symbol,
                )
            except Exception as e:
                print(f"Error reading balance for {address}", e)
        return None

    def get_detailed_info_schema(self) -> list | None:
        return ["Token Address", "Symbol", "Name", "Balance"]

    def get_detailed_info(self, address: str) -> list | None:
        url = f"https://deep-index.moralis.io/api/v2.2/{address}/erc20?chain={self._chain_query}"
        headers = {"accept": "application/json", "X-API-Key": MORALIS_API}

        response = requests.get(url, headers=headers)

        if response.status_code == 200:
            try:
                tokens = []
                data = response.json()
                for token in data:
                    try:
                        tokens.append(
                            [
                                token["token_address"],
                                token["symbol"],
                                token["name"],
                                token["balance"],
                            ]
                        )
                    except Exception as e:
                        print(f"Error reading token for {address}", e)
                        continue
                return tokens
            except Exception as e:
                print(f"Error reading balance for {address}", e)
        else:
            print(
                f"Error fetching data on {self.name} for address {address}: {response.status_code}"
            )

        return None


# Since we don't know which chains these addresses exist on we just try the n most popular ones
chains: list[Chain] = [
    BTCChain(),
    EVMChain("Ethereum-Mainnet", "eth", "ETH", 1e19),
    EVMChain("Binance-Smart-Chain", "bsc", "BNB", 1e19),
    EVMChain("Polygon", "polygon", "MATIC", 1e19),
]


def to_csv(address: str):

    for chain in chains:
        info = chain.get_basic_info(address)
        if info is None:
            continue
        print(f"Address {address} found on chain {chain.name}")

        with open(
            f"{chain.name}_{address}.csv", mode="w", newline="", encoding="utf-8"
        ) as file:
            writer = csv.writer(file)
            writer.writerow(["Address", "Chain", "Balance", "Symbol"])
            writer.writerow([info.address, info.chain, str(info.balance), info.symbol])
            writer.writerow([])

            header = chain.get_detailed_info_schema()
            if header is not None:
                writer.writerow(header)

            detailed_info = chain.get_detailed_info(address)
            if detailed_info is not None:
                for info in detailed_info:
                    writer.writerow(info)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("wallet", help="Wallet address")
    parser.add_argument(
        "--moralis-api",
        help="Moralis API key (can also be set via MORALIS_API environment variable)",
    )

    args = parser.parse_args()

    if MORALIS_API is None:
        MORALIS_API = args.moralis_api

    assert MORALIS_API is not None

    address: str = args.wallet

    to_csv(address)
