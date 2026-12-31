from .backup_service import BackupResult, quick_backup_drive
from .command_runner import CommandResult, is_admin, run_command, run_powershell
from .drive_detector import DriveDetector, compute_health_score
from .fake_capacity import FakeCapacityResult, test_real_capacity
from .repair_engines import WindowsRepairEngine
from .safety import SafetyGuard, SafetyViolationError

__all__ = [
    "BackupResult",
    "CommandResult",
    "DriveDetector",
    "FakeCapacityResult",
    "SafetyGuard",
    "SafetyViolationError",
    "WindowsRepairEngine",
    "compute_health_score",
    "is_admin",
    "quick_backup_drive",
    "run_command",
    "run_powershell",
    "test_real_capacity",
]
