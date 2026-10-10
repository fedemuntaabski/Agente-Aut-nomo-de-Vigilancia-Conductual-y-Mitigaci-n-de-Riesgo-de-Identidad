"""SMTP falso compartido por los tests de notificaciones: nunca envia nada."""


class FakeSMTP:
    enviados: list = []
    falla = False

    def __init__(self, host, port, timeout=None):
        self.host, self.port = host, port

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False

    def starttls(self):
        pass

    def login(self, user, password):
        pass

    def send_message(self, msg):
        if FakeSMTP.falla:
            raise OSError("smtp caido")
        FakeSMTP.enviados.append(msg)
