from __future__ import annotations

import pytest
from pydantic import ValidationError

from app.core.settings import Settings


def test_cors_wildcard_with_credentials_is_invalid():
    with pytest.raises(ValidationError):
        Settings(
            APP_ENV="prod",
            CORS_ALLOWED_ORIGINS="*",
            CORS_ALLOW_CREDENTIALS=True,
        )
