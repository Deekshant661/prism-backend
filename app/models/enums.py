import enum


class FundCategory(str, enum.Enum):
    """Mutual fund category classification."""
    LARGE_CAP = "LARGE_CAP"
    MID_CAP = "MID_CAP"
    SMALL_CAP = "SMALL_CAP"
    FLEXI_CAP = "FLEXI_CAP"
    ELSS = "ELSS"
    INDEX = "INDEX"
    DEBT = "DEBT"
    BALANCED_ADVANTAGE = "BALANCED_ADVANTAGE"


class DataSufficiency(str, enum.Enum):
    """Data sufficiency classification for fund metrics."""
    FULL = "FULL"           # 5Y+ NAV history, all metrics calculated
    PARTIAL = "PARTIAL"     # 1-5Y history, only available metrics calculated
    INSUFFICIENT = "INSUFFICIENT"  # <1Y data, skip all calculations
