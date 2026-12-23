from __future__ import annotations

# Compatibility shim kept while the codebase migrates to domain-specific schema modules.
from app.schemas.chart import *  # noqa: F401,F403
from app.schemas.commands import *  # noqa: F401,F403
from app.schemas.common import *  # noqa: F401,F403
from app.schemas.comparator import *  # noqa: F401,F403
from app.schemas.fixed_income import *  # noqa: F401,F403
from app.schemas.fred import *  # noqa: F401,F403
from app.schemas.help import *  # noqa: F401,F403
from app.schemas.launchpad import *  # noqa: F401,F403
from app.schemas.market import *  # noqa: F401,F403
from app.schemas.portfolio import *  # noqa: F401,F403
from app.schemas.simulator import *  # noqa: F401,F403
