
from dataclasses import dataclass, field
from typing import Any, List, Optional


from src.models.enums.warning_level import WarningLevel
from src.models.enums.validation_error_type import ValidationErrorType


# Replace this with your actual CsvValidation base class implementation
@dataclass
class CsvValidation:
    row: int
    column: str
    value: Optional[Any] = None



@dataclass
class ValidationError(CsvValidation):
    warning_level: WarningLevel
    error: ValidationErrorType
    message_params: List[Any] = field(default_factory=list)
    file_name: Optional[str] = None

    def __init__(self,
                 warning_level: WarningLevel,
                 error: ValidationErrorType,
                 column_name: str,
                 message_params: Optional[List[Any]] = None,
                 row: int = -1,
                 file_name: Optional[str] = None):
        super().__init__(row=row, column=column_name, value=None)
        self.warning_level = warning_level
        self.error = error
        self.message_params = message_params or []
        self.file_name = file_name
