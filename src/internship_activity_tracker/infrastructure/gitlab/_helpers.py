def parse_gid(gid: str | int | None) -> int | None:
    """Convert 'gid://gitlab/Project/123' to 123, or pass through plain integers."""
    if gid is None:
        return None
    if isinstance(gid, int):
        return gid
    try:
        return int(gid.split("/")[-1])
    except (ValueError, IndexError, AttributeError):
        return None
