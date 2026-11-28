"""Tela 1 — Conexão: host, credenciais OAuth 1.0, "Lembrar credenciais", parâmetros e "Testar conexão"."""
from __future__ import annotations

from PySide6.QtWidgets import (
    QCheckBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from docbridge.credentials import Credentials
from docbridge.ui.widgets import Page, fluig_message, help_label, status_label

CLOCK_SKEW_WARNING_S = 60


class ConnectionPage(Page):
    title = "Conexão"

    def __init__(self, session, dialogs, tasks, parent=None) -> None:
        super().__init__(session, dialogs, tasks, parent)
        layout = QVBoxLayout(self)
        layout.addWidget(
            help_label(
                "Informe o endereço do Fluig e as chaves do aplicativo OAuth 1.0 (Painel de Controle → OAuth "
                "Provider / Aplicativos), de um usuário de integração dedicado. As chaves ficam só na memória; "
                "marque \"Lembrar credenciais\" para guardá-las no cofre do sistema operacional."
            )
        )
        auth = QGroupBox("Fluig e credenciais OAuth 1.0")
        form = QFormLayout(auth)
        self.host = QLineEdit()
        self.host.setPlaceholderText("https://fluig.example.com")
        self.host.setToolTip("Endereço do Fluig, sempre com https://")
        self.consumer_key = QLineEdit()
        self.consumer_secret = QLineEdit()
        self.consumer_secret.setEchoMode(QLineEdit.Password)
        self.token = QLineEdit()
        self.token_secret = QLineEdit()
        self.token_secret.setEchoMode(QLineEdit.Password)
        for widget, tip in (
            (self.consumer_key, "Consumer key do aplicativo OAuth"),
            (self.consumer_secret, "Consumer secret do aplicativo OAuth"),
            (self.token, "Access token do usuário de integração"),
            (self.token_secret, "Token secret do usuário de integração"),
        ):
            widget.setToolTip(tip)
        form.addRow("Host do Fluig", self.host)
        form.addRow("Consumer key", self.consumer_key)
        form.addRow("Consumer secret", self.consumer_secret)
        form.addRow("Token", self.token)
        form.addRow("Token secret", self.token_secret)
        self.remember = QCheckBox("Lembrar credenciais (guarda no cofre do sistema operacional)")
        form.addRow("", self.remember)
        layout.addWidget(auth)

        buttons = QHBoxLayout()
        self.test_button = QPushButton("Testar conexão")
        self.test_button.clicked.connect(self.test_connection)
        self.forget_button = QPushButton("Esquecer credenciais")
        self.forget_button.setToolTip("Remove as credenciais deste projeto do cofre do sistema")
        self.forget_button.clicked.connect(self.forget)
        buttons.addWidget(self.test_button)
        buttons.addWidget(self.forget_button)
        buttons.addStretch()
        layout.addLayout(buttons)
        self.result = status_label()
        layout.addWidget(self.result)

        params = QGroupBox("Parâmetros do ambiente (deste projeto)")
        pform = QFormLayout(params)
        self.limit_mb = QSpinBox()
        self.limit_mb.setRange(1, 100_000)
        self.limit_mb.setSuffix(" MB")
        self.limit_mb.setToolTip("Arquivos maiores ficam REJEITADO na validação")
        self.workers = QSpinBox()
        self.workers.setRange(1, 16)
        self.workers.setToolTip("Envios em paralelo. Comece com 2 e meça no piloto")
        self.retries = QSpinBox()
        self.retries.setRange(1, 10)
        self.retries.setToolTip("Tentativas por requisição em erro de rede, 5xx ou 429")
        self.page_size = QSpinBox()
        self.page_size.setRange(10, 5000)
        self.page_size.setToolTip("Itens por página ao listar as pastas no Fluig")
        self.failure_limit = QSpinBox()
        self.failure_limit.setRange(1, 1000)
        self.failure_limit.setToolTip("Falhas seguidas que pausam a execução")
        pform.addRow("Limite por arquivo", self.limit_mb)
        pform.addRow("Workers (padrão)", self.workers)
        pform.addRow("Tentativas", self.retries)
        pform.addRow("Itens por página", self.page_size)
        pform.addRow("Falhas seguidas para pausar", self.failure_limit)
        layout.addWidget(params)
        layout.addStretch()

        for widget in (self.host, self.consumer_key, self.consumer_secret, self.token, self.token_secret):
            widget.textEdited.connect(self._invalidate)

    # ---- dados <-> tela ----------------------------------------------

    def enter(self) -> None:
        s = self.session.settings
        self.host.setText(s.host)
        self.limit_mb.setValue(max(1, s.upload_limit_bytes // (1024 * 1024)))
        self.workers.setValue(s.workers)
        self.retries.setValue(s.max_retries)
        self.page_size.setValue(s.page_size)
        self.failure_limit.setValue(s.consecutive_failure_limit)
        creds = self.session.creds or self.session.recall_credentials()
        if creds is not None:
            self.consumer_key.setText(creds.consumer_key)
            self.consumer_secret.setText(creds.consumer_secret)
            self.token.setText(creds.token)
            self.token_secret.setText(creds.token_secret)
        self.remember.setChecked(self.session.recall_credentials() is not None)
        if self.session.connection is not None:
            self.result.setText(self._report_text(self.session.connection))

    def _invalidate(self) -> None:
        self.session.connection = None
        self.result.setText("")
        self.changed.emit()

    def save_params(self) -> None:
        s = self.session.settings
        s.host = self.host.text().strip().rstrip("/")
        s.upload_limit_bytes = self.limit_mb.value() * 1024 * 1024
        s.workers = self.workers.value()
        s.max_retries = self.retries.value()
        s.page_size = self.page_size.value()
        s.consecutive_failure_limit = self.failure_limit.value()
        self.session.save_settings()

    def _credentials(self) -> Credentials | None:
        values = [w.text().strip() for w in (self.consumer_key, self.consumer_secret, self.token, self.token_secret)]
        return Credentials(*values) if all(values) else None

    # ---- ações -------------------------------------------------------

    def test_connection(self) -> None:
        host = self.host.text().strip()
        if not host.lower().startswith("https://"):
            self.dialogs.error("Host inválido", "Informe o endereço do Fluig começando com https://")
            return
        creds = self._credentials()
        if creds is None:
            self.dialogs.error("Credenciais incompletas", "Preencha as quatro chaves OAuth: consumer key/secret e token/secret.")
            return
        self.save_params()
        if not self.session.set_credentials(creds, remember_them=self.remember.isChecked()):
            self.remember.setChecked(False)
            self.dialogs.warning(
                "Cofre do sistema indisponível",
                "Não foi possível guardar as credenciais no cofre do sistema operacional (no Linux, GNOME Keyring "
                "ou KWallet). Elas ficam só na memória e serão pedidas de novo na próxima abertura do projeto.",
            )
        self.result.setText("Testando a conexão…")
        self.test_button.setEnabled(False)
        self.tasks.run(self.session.test_connection, self._tested, self._failed)

    def _report_text(self, report) -> str:
        lines = [
            "Conexão OK.",
            f"Tipos de documento: {report.document_types}. Assuntos: {report.topics}.",
        ]
        if report.clock_skew_s is None:
            lines.append("O servidor não informou a hora; não foi possível conferir o relógio.")
        else:
            lines.append(f"Diferença de relógio com o servidor: {report.clock_skew_s:.1f} s.")
            if abs(report.clock_skew_s) > CLOCK_SKEW_WARNING_S:
                lines.append(
                    "ATENÇÃO: o relógio desta máquina está muito diferente do servidor e o OAuth pode falhar. "
                    "Corrija com w32tm /resync (Windows) ou timedatectl/chrony (Linux)."
                )
        return "\n".join(lines)

    def _tested(self, report) -> None:
        self.test_button.setEnabled(True)
        self.result.setText(self._report_text(report))
        self.changed.emit()

    def _failed(self, exc: Exception) -> None:
        self.test_button.setEnabled(True)
        self.session.connection = None
        self.result.setText(f"Falha na conexão: {fluig_message(exc)}")
        self.changed.emit()

    def forget(self) -> None:
        self.session.forget_credentials()
        self.remember.setChecked(False)
        self.dialogs.info("Credenciais", "As credenciais deste projeto foram removidas do cofre do sistema.")

    # ---- navegação ---------------------------------------------------

    def can_advance(self) -> bool:
        return self.session.connection is not None

    def advance(self) -> None:
        self.save_params()
        self.session.start_new_import()
        self.go.emit(self.index + 1)
