class VTONError(Exception):
    """Any expected, user-presentable try-on failure."""


class VTONUnavailable(VTONError):
    pass


class NoPersonError(VTONError):
    pass


class GarmentError(VTONError):
    pass
