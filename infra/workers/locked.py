"""Encrypts everything before it goes to Temporal Cloud, so emails and names never sit there in plain text."""

import dataclasses
from base64 import urlsafe_b64encode
from collections.abc import Sequence
from hashlib import sha256

from cryptography.fernet import Fernet
from temporalio.api.common.v1 import Payload
from temporalio.converter import DataConverter, DefaultFailureConverterWithEncodedAttributes, PayloadCodec

ENCODING = b"binary/encrypted"


class Lock(PayloadCodec):
    def __init__(self, key: str) -> None:
        self.box = Fernet(urlsafe_b64encode(sha256(b"temporal:" + key.encode()).digest()))

    async def encode(self, payloads: Sequence[Payload]) -> list[Payload]:
        return [Payload(metadata={"encoding": ENCODING}, data=self.box.encrypt(p.SerializeToString())) for p in payloads]

    async def decode(self, payloads: Sequence[Payload]) -> list[Payload]:
        return [Payload.FromString(self.box.decrypt(p.data)) if p.metadata.get("encoding") == ENCODING else p for p in payloads]


def locked(key: str) -> DataConverter:
    return dataclasses.replace(
        DataConverter.default, payload_codec=Lock(key), failure_converter_class=DefaultFailureConverterWithEncodedAttributes
    )
