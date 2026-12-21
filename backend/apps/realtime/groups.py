"""Channel-layer group names. A group is a named set of open sockets;
group_send delivers to all of them, in whichever process they live.
Allowed characters: letters, digits, - _ . (max 100)."""


def org_group(organization_id) -> str:
    """Every socket open on this org: incident updates go here."""
    return f"org.{organization_id}"


def user_group(user_id) -> str:
    """Every socket this user has open, in any org: revocations go here."""
    return f"user.{user_id}"
