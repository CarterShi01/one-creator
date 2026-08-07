"""Small explicit port container used by composition-root wiring."""


class PortSet:
    def __init__(self, **defaults):
        self._values = dict(defaults)

    def configure(self, **values):
        for name, value in values.items():
            if value is not None:
                self._values[name] = value

    def get(self, name, default=None):
        return self._values.get(name, default)

    def require(self, name, message=None):
        value = self.get(name)
        if value is None:
            raise RuntimeError(message or "port %s 未注入" % name)
        return value
