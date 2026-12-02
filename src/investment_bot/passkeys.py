"""Passkeys for the web app's dangerous actions (story 5; design document: dangerous actions ask for a passkey).

Ivan registers his phone's passkey once, with a short-lived code he creates on the server:

    docker compose exec web python -m investment_bot.passkeys

Then every stop or resume in the web app is a passkey challenge for that exact action, used once, valid for two
minutes. The web app is reachable only through Tailscale, over HTTPS, which passkeys require.
"""

import hashlib
import json
import secrets
import time
from pathlib import Path

from webauthn import (
    generate_authentication_options,
    generate_registration_options,
    options_to_json,
    verify_authentication_response,
    verify_registration_response,
)
from webauthn.helpers import base64url_to_bytes, bytes_to_base64url
from webauthn.helpers.structs import (
    AuthenticatorSelectionCriteria,
    PublicKeyCredentialDescriptor,
    ResidentKeyRequirement,
    UserVerificationRequirement,
)

CODE_SECONDS = 15 * 60
CHALLENGE_SECONDS = 120


class PasskeyError(Exception):
    pass


def _hash(code: str) -> str:
    return hashlib.sha256(code.strip().encode()).hexdigest()


def new_registration_code(state_dir: Path, now: float | None = None) -> str:
    """A code to register a passkey, valid for 15 minutes; only its hash is kept."""
    code = f"{secrets.randbelow(10**8):08d}"
    Path(state_dir).mkdir(parents=True, exist_ok=True)
    (Path(state_dir) / "passkey_code.json").write_text(
        json.dumps({"hash": _hash(code), "expires": (now or time.time()) + CODE_SECONDS}))
    return code


class Passkeys:
    def __init__(self, state_dir: Path, rp_id: str, origin: str, clock=time.time):
        self.state_dir, self.rp_id, self.origin, self.clock = Path(state_dir), rp_id, origin, clock
        self.pending: dict[str, dict] = {}  # request id -> challenge, what it is for, expiry

    # Stored credentials
    def _credentials(self) -> list[dict]:
        path = self.state_dir / "passkeys.json"
        return json.loads(path.read_text()) if path.exists() else []

    def _save(self, credentials: list[dict]) -> None:
        (self.state_dir / "passkeys.json").write_text(json.dumps(credentials, indent=1))

    def registered(self) -> bool:
        return bool(self._credentials())

    def _check_code(self, code: str) -> None:
        path = self.state_dir / "passkey_code.json"
        stored = json.loads(path.read_text()) if path.exists() else None
        if not stored or stored["expires"] < self.clock() or stored["hash"] != _hash(code):
            raise PasskeyError("El código no es válido o ha caducado. Crea otro en el servidor.")

    def _remember(self, challenge: bytes, purpose: dict) -> str:
        request_id = secrets.token_urlsafe(16)
        self.pending[request_id] = {"challenge": challenge, "purpose": purpose,
                                    "expires": self.clock() + CHALLENGE_SECONDS}
        return request_id

    def _take(self, request_id: str) -> dict:
        request = self.pending.pop(request_id, None)  # used once
        if not request or request["expires"] < self.clock():
            raise PasskeyError("La confirmación ha caducado. Vuelve a intentarlo.")
        return request

    # Registration
    def registration_options(self, code: str) -> dict:
        self._check_code(code)
        options = generate_registration_options(
            rp_id=self.rp_id, rp_name="Bot de trading", user_name="ivan", user_display_name="Ivan",
            user_id=b"ivan", exclude_credentials=[PublicKeyCredentialDescriptor(id=base64url_to_bytes(c["id"]))
                                                  for c in self._credentials()],
            authenticator_selection=AuthenticatorSelectionCriteria(
                resident_key=ResidentKeyRequirement.PREFERRED, user_verification=UserVerificationRequirement.REQUIRED))
        request_id = self._remember(options.challenge, {"register": True})
        return {"request_id": request_id, "options": json.loads(options_to_json(options))}

    def verify_registration(self, request_id: str, code: str, credential: dict) -> None:
        self._check_code(code)
        request = self._take(request_id)
        try:
            verified = verify_registration_response(credential=credential, expected_challenge=request["challenge"],
                                                    expected_rp_id=self.rp_id, expected_origin=self.origin,
                                                    require_user_verification=True)
        except Exception as error:
            raise PasskeyError(f"No se pudo registrar la passkey: {error}") from error
        self._save(self._credentials() + [{"id": bytes_to_base64url(verified.credential_id),
                                           "public_key": bytes_to_base64url(verified.credential_public_key),
                                           "sign_count": verified.sign_count}])
        (self.state_dir / "passkey_code.json").unlink(missing_ok=True)  # one code, one passkey

    # Confirming an action
    def action_options(self, purpose: dict) -> dict:
        credentials = self._credentials()
        if not credentials:
            raise PasskeyError("Todavía no hay ninguna passkey registrada.")
        options = generate_authentication_options(
            rp_id=self.rp_id, user_verification=UserVerificationRequirement.REQUIRED,
            allow_credentials=[PublicKeyCredentialDescriptor(id=base64url_to_bytes(c["id"])) for c in credentials])
        return {"request_id": self._remember(options.challenge, purpose), "options": json.loads(options_to_json(options))}

    def verify_action(self, request_id: str, credential: dict) -> dict:
        """The action the passkey confirmed, or PasskeyError."""
        request = self._take(request_id)
        credentials = self._credentials()
        stored = next((c for c in credentials if c["id"] == credential.get("rawId", credential.get("id"))), None)
        if stored is None:
            raise PasskeyError("Esa passkey no está registrada.")
        try:
            verified = verify_authentication_response(
                credential=credential, expected_challenge=request["challenge"], expected_rp_id=self.rp_id,
                expected_origin=self.origin, credential_public_key=base64url_to_bytes(stored["public_key"]),
                credential_current_sign_count=stored["sign_count"], require_user_verification=True)
        except Exception as error:
            raise PasskeyError(f"La passkey no se pudo verificar: {error}") from error
        stored["sign_count"] = verified.new_sign_count
        self._save(credentials)
        return request["purpose"]


def main() -> None:
    import os

    code = new_registration_code(Path(os.environ.get("BOT_STATE_DIR", "state")))
    print(f"Código para registrar tu passkey (15 minutos): {code}")


if __name__ == "__main__":
    main()
