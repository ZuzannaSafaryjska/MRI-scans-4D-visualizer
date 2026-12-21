"""Qt Login Dialog for role-based clinical authentication."""

from __future__ import annotations

from qtpy.QtWidgets import (
    QDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
)

from mri_visualizer.data.auth import AuthService
from mri_visualizer.data.models import User, UserSession


class LoginDialog(QDialog):
    """Modal login dialog shown before opening the Napari viewer."""

    def __init__(self, auth_service: AuthService, parent=None) -> None:
        super().__init__(parent)
        self.auth_service = auth_service
        self.authenticated_user: User | None = None
        self.active_session: UserSession | None = None

        self.setWindowTitle("4D MRI Visualizer — Sign In")
        self.setMinimumWidth(340)

        self.username_input = QLineEdit()
        self.username_input.setPlaceholderText("Enter username")

        self.password_input = QLineEdit()
        self.password_input.setPlaceholderText("Enter password")
        self.password_input.setEchoMode(QLineEdit.Password)

        form = QFormLayout()
        form.addRow("Username:", self.username_input)
        form.addRow("Password:", self.password_input)

        self.login_btn = QPushButton("Sign In")
        self.login_btn.setDefault(True)
        self.login_btn.clicked.connect(self._handle_login)

        cancel_btn = QPushButton("Cancel")
        cancel_btn.clicked.connect(self.reject)

        buttons = QHBoxLayout()
        buttons.addStretch()
        buttons.addWidget(cancel_btn)
        buttons.addWidget(self.login_btn)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Sign in with your clinical account to start an audited session."))
        layout.addLayout(form)
        layout.addLayout(buttons)

    def _handle_login(self) -> None:
        username = self.username_input.text().strip()
        password = self.password_input.text()
        if not username or not password:
            QMessageBox.warning(self, "Missing Credentials", "Please enter username and password.")
            return

        result = self.auth_service.login(username, password)
        if result is None:
            QMessageBox.critical(self, "Sign In Failed", "Invalid username or password.")
            self.password_input.clear()
            return

        self.authenticated_user, self.active_session = result
        self.accept()
