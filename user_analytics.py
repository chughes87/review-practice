"""
User analytics module for tracking and summarizing user activity.
"""

from datetime import datetime, timedelta
from collections import defaultdict


def parse_log_entry(line):
    """Parse a single log line into a structured dict.

    Expected format: "timestamp|user_id|action|duration_ms"
    Example: "2026-01-15T10:30:00|user_42|page_view|320"
    """
    parts = line.strip().split("|")
    if len(parts) != 4:
        return None

    timestamp_str, user_id, action, duration_ms = parts

    try:
        timestamp = datetime.fromisoformat(timestamp_str)
        duration = int(duration_ms)
    except (ValueError, TypeError):
        return None

    return {
        "timestamp": timestamp,
        "user_id": user_id,
        "action": action,
        "duration_ms": duration,
    }


def parse_logs(raw_text):
    """Parse multiple log lines and return list of valid entries."""
    entries = []
    for line in raw_text.strip().splitlines():
        entry = parse_log_entry(line)
        if entry:
            entries.append(entry)
    return entries


def compute_user_summaries(entries):
    """Compute per-user summary statistics from log entries.

    Returns a dict mapping user_id to a summary dict containing:
      - total_actions: number of actions
      - total_duration_ms: sum of durations
      - avg_duration_ms: average duration per action
      - first_seen: earliest timestamp
      - last_seen: latest timestamp
      - unique_actions: set of distinct action types
    """
    user_data = defaultdict(lambda: {
        "total_actions": 0,
        "total_duration_ms": 0,
        "first_seen": None,
        "last_seen": None,
        "unique_actions": set(),
    })

    for entry in entries:
        uid = entry["user_id"]
        data = user_data[uid]

        data["total_actions"] += 1
        data["total_duration_ms"] += entry["duration_ms"]
        data["unique_actions"].add(entry["action"])

        ts = entry["timestamp"]
        if data["first_seen"] is None or ts < data["first_seen"]:
            data["first_seen"] = ts
        if data["last_seen"] is None or ts > data["last_seen"]:
            data["last_seen"] = ts

    # Compute averages
    summaries = {}
    for uid, data in user_data.items():
        data["avg_duration_ms"] = data["total_duration_ms"] / data["total_actions"]
        summaries[uid] = data

    return summaries


def get_active_users(summaries, since, until=None):
    """Return list of user_ids that were active in the given time window.

    Args:
        summaries: output of compute_user_summaries
        since: datetime, start of window (inclusive)
        until: datetime, end of window (inclusive). Defaults to now.
    """
    if until is None:
        until = datetime.now()

    active = []
    for uid, data in summaries.items():
        if data["first_seen"] >= since and data["last_seen"] <= until:
            active.append(uid)
    return active


def find_top_users(summaries, metric="total_actions", top_n=10):
    """Return the top N users sorted by the given metric (descending).

    Args:
        summaries: output of compute_user_summaries
        metric: key to sort by (e.g. "total_actions", "avg_duration_ms")
        top_n: how many users to return

    Returns:
        List of (user_id, metric_value) tuples.
    """
    ranked = sorted(
        summaries.items(),
        key=lambda item: item[1][metric],
        reverse=True,
    )
    return [(uid, data[metric]) for uid, data in ranked[:top_n]]


def generate_report(raw_text, since_days=30, top_n=5):
    """Generate a full analytics report from raw log text.

    Args:
        raw_text: multiline string of log entries
        since_days: how many days back to look for active users
        top_n: how many top users to include

    Returns:
        A dict with report sections.
    """
    entries = parse_logs(raw_text)
    if not entries:
        return {"error": "No valid log entries found."}

    summaries = compute_user_summaries(entries)
    since = datetime.now() - timedelta(days=since_days)
    active_users = get_active_users(summaries, since)

    report = {
        "total_entries": len(entries),
        "unique_users": len(summaries),
        "active_users_last_{}_days".format(since_days): len(active_users),
        "top_by_actions": find_top_users(summaries, "total_actions", top_n),
        "top_by_avg_duration": find_top_users(summaries, "avg_duration_ms", top_n),
    }

    return report


def format_duration(ms):
    """Convert milliseconds to a human-readable string like '2m 15s'."""
    seconds = ms / 1000
    minutes = int(seconds // 60)
    remaining_seconds = int(seconds) % 60

    if minutes > 0:
        return f"{minutes}m {remaining_seconds}s"
    return f"{remaining_seconds}s"


def filter_entries(entries, user_id=None, action=None, min_duration=None, max_duration=None):
    """Filter log entries by various criteria.

    All filters are optional. Only entries matching ALL provided filters are returned.
    """
    results = []
    for entry in entries:
        if user_id and entry["user_id"] != user_id:
            continue
        if action and entry["action"] != action:
            continue
        if min_duration is not None and entry["duration_ms"] < min_duration:
            continue
        if max_duration is not None and entry["duration_ms"] > max_duration:
            continue
        results.append(entry)
    return results


def compute_hourly_distribution(entries):
    """Compute action counts per hour-of-day (0-23).

    Returns a dict mapping hour (int) -> count.
    """
    distribution = {}
    for hour in range(24):
        distribution[hour] = 0

    for entry in entries:
        hour = entry["timestamp"].hour
        distribution[hour] += 1

    return distribution


def detect_anomalies(entries, threshold_factor=3.0):
    """Detect entries with unusually high duration.

    An entry is anomalous if its duration exceeds the mean duration
    by more than threshold_factor standard deviations.

    Returns list of anomalous entries.
    """
    if not entries:
        return []

    durations = [e["duration_ms"] for e in entries]
    mean = sum(durations) / len(durations)
    variance = sum((d - mean) ** 2 for d in durations) / len(durations)
    std_dev = variance ** 0.5

    threshold = mean + threshold_factor * std_dev

    return [e for e in entries if e["duration_ms"] > threshold]
