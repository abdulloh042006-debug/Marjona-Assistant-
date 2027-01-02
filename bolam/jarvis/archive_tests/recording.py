"""Only synthetic peers. No account, connection library or address-book discovery."""
from bolam_local.messages import Address, Receipt

ALIAS = "Sinov Beta"
DEST = Address("test-account-1", "peer-7421", ALIAS)
TEXT = "Ertaga  soat 9 da."
SEND = f"Telegramda «{ALIAS}»ga «{TEXT}» yubor"


class Recording:
    def __init__(self, peers=(DEST,), *, failure=None):
        self.peers = peers
        self.failure = failure
        self.found = []
        self.sent = []
        self.checks = []
        self.receipts = []

    def resolve(self, name):
        self.found.append(name)
        return tuple(peer for peer in self.peers if peer.name == name)

    def allowed(self, address):
        return address == DEST

    def send_once(self, request_id, address, text):
        self.sent.append((request_id, address.account, address.peer, text))
        receipt = Receipt(request_id, address, text, "test-receipt-01")
        if self.failure == "unknown":
            raise TimeoutError
        self.receipts.append(receipt)
        if self.failure == "late":
            raise TimeoutError
        return receipt

    def receipt(self, request_id, address):
        self.checks.append((request_id, address))
        return self.receipts[0] if self.receipts else None
