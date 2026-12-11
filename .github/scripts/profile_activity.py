import json
import os
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.request import Request, urlopen
from xml.etree.ElementTree import Element, ElementTree, SubElement


CALENDAR_QUERY = """
query($user: String!, $start: DateTime!, $end: DateTime!) {
  user(login: $user) {
    contributionsCollection(from: $start, to: $end) {
      contributionCalendar {
        weeks {
          contributionDays { date contributionCount }
        }
      }
    }
  }
}
"""


def fetch_calendar(start, end):
    payload = {
        "query": CALENDAR_QUERY,
        "variables": {
            "user": os.environ["PROFILE_USER"],
            "start": start.isoformat(),
            "end": end.isoformat(),
        },
    }
    request = Request(
        os.environ["GITHUB_GRAPHQL_URL"],
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {os.environ['GH_TOKEN']}",
            "Content-Type": "application/json",
        },
    )
    with urlopen(request, timeout=20) as response:
        result = json.load(response)
    if result.get("errors"):
        raise RuntimeError(result["errors"][0]["message"])

    calendar = result["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    return {
        date.fromisoformat(day["date"]): day["contributionCount"]
        for week in calendar["weeks"]
        for day in week["contributionDays"]
    }


def draw_activity(days, counts, path):
    chart = Element("svg", {
        "xmlns": "http://www.w3.org/2000/svg", "width": "900", "height": "215",
        "viewBox": "0 0 900 215", "role": "img", "aria-labelledby": "title",
    })
    SubElement(chart, "title", id="title").text = "Contribuições nos últimos 31 dias"
    SubElement(chart, "style").text = """
        text { font: 13px system-ui, sans-serif; fill: #57606a; }
        .heading { font-size: 18px; font-weight: 600; fill: #007b6b; }
        .grid { stroke: #8c959f; stroke-opacity: .35; }
        .series { stroke: #007b6b; }
        .point { fill: #007b6b; }
        @media (prefers-color-scheme: dark) {
            text { fill: #c9d1d9; }
            .heading, .point { fill: #00ffc3; }
            .series { stroke: #00ffc3; }
        }
    """
    SubElement(chart, "text", {"x": "450", "y": "28", "text-anchor": "middle", "class": "heading"}).text = (
        "Contribuições nos últimos 31 dias"
    )

    left, right, top, bottom = 55, 865, 49, 174
    tick_step = max(1, (max(counts) + 3) // 4)
    upper = tick_step * 4
    for tick in range(5):
        y = str(bottom - (bottom - top) * tick / 4)
        SubElement(chart, "line", {"x1": str(left), "x2": str(right), "y1": y, "y2": y, "class": "grid"})
        SubElement(chart, "text", {"x": "45", "y": y, "dy": ".35em", "text-anchor": "end"}).text = str(tick * tick_step)

    points = []
    for index, (day, count) in enumerate(zip(days, counts)):
        x = left + (right - left) * index / 30
        y = bottom - (bottom - top) * count / upper
        points.append((x, y))
        if index % 5 == 0:
            SubElement(chart, "text", {"x": f"{x:.2f}", "y": "198", "text-anchor": "middle"}).text = day.strftime("%d/%m")

    SubElement(chart, "polyline", {
        "class": "series", "fill": "none", "stroke-width": "2.5",
        "stroke-linejoin": "round", "points": " ".join(f"{x:.2f},{y:.2f}" for x, y in points),
    })
    for day, count, (x, y) in zip(days, counts, points):
        point = SubElement(chart, "circle", {"class": "point", "cx": f"{x:.2f}", "cy": f"{y:.2f}", "r": "3"})
        SubElement(point, "title").text = f"{day:%d/%m/%Y} · {count}"

    path.parent.mkdir(parents=True, exist_ok=True)
    ElementTree(chart).write(path, encoding="utf-8", xml_declaration=True)


if __name__ == "__main__":
    end = datetime.now(timezone.utc)
    start = (end - timedelta(days=30)).replace(hour=0, minute=0, second=0, microsecond=0)
    calendar = fetch_calendar(start, end)
    if not calendar:
        raise RuntimeError("GitHub returned an empty contribution calendar")
    days = [start.date() + timedelta(days=offset) for offset in range(31)]
    draw_activity(days, [calendar.get(day, 0) for day in days], Path("dist/activity.svg"))
