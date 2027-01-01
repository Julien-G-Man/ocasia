"""Shared by the account tests."""


class _InlineThread:
    def __init__(self, target, args=(), daemon=None):
        self.run = lambda: target(*args)

    def start(self):
        self.run()
