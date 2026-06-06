# Import all models so that Base.metadata is populated for Alembic
from app.models.fund import Fund
from app.models.nav_history import NAVHistory
from app.models.fund_metrics import FundMetrics
from app.models.holdings import Holding
from app.models.sector_allocation import SectorAllocation
from app.models.scheme import Scheme
from app.models.enums import FundCategory, DataSufficiency

__all__ = [
    "Fund",
    "NAVHistory",
    "FundMetrics",
    "Holding",
    "SectorAllocation",
    "Scheme",
    "FundCategory",
    "DataSufficiency",
]
