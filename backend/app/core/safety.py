class SafetyState:
    emergency_stop: bool = False
    api_errors: int = 0

    @classmethod
    def trip(cls, reason: str = "Emergency stop activated") -> str:
        cls.emergency_stop = True
        return reason

    @classmethod
    def reset(cls) -> None:
        cls.emergency_stop = False
        cls.api_errors = 0
