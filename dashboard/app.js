(function () {
  "use strict";

  function text(id, value) {
    var el = document.getElementById(id);
    if (el) el.textContent = value;
  }

  function badge(text, kind) {
    var span = document.createElement("span");
    span.className = "badge " + (kind || "");
    span.textContent = text;
    return span;
  }

  function renderHeatmap(days) {
    var host = document.getElementById("heatmap");
    host.innerHTML = "";
    if (!days || !days.length) {
      host.textContent = "no contribution data";
      return;
    }
    // Pad the first week so columns start on Sunday.
    var first = days[0];
    var firstDate = new Date(first.date + "T00:00:00Z");
    for (var pad = 0; pad < firstDate.getUTCDay(); pad++) {
      var empty = document.createElement("i");
      empty.className = "lvl0";
      empty.style.visibility = "hidden";
      host.appendChild(empty);
    }
    days.forEach(function (day) {
      var cell = document.createElement("i");
      cell.className = "lvl" + day.level;
      cell.title = day.date + ": " + day.count + " contribution" + (day.count === 1 ? "" : "s");
      host.appendChild(cell);
    });
  }

  function renderHealth(health) {
    var host = document.getElementById("health");
    host.innerHTML = "";
    if (!health || !health.repository) {
      host.textContent = "no health data";
      return;
    }
    var rows = [
      ["Score", health.score + "/100", health.score >= 80 ? "ok" : health.score >= 50 ? "warn" : "bad"],
      ["Failing CI", String((health.ci && health.ci.failing || []).length), (health.ci && health.ci.failing && health.ci.failing.length) ? "bad" : "ok"],
      ["Stale PRs", String((health.stale_pull_requests || []).length), (health.stale_pull_requests || []).length ? "warn" : "ok"],
      ["Stale issues", String((health.stale_issues || []).length), (health.stale_issues || []).length ? "warn" : "ok"],
      ["Dependency alerts", String(((health.dependencies || {}).alerts || []).length), ((health.dependencies || {}).alerts || []).length ? "bad" : "ok"]
    ];
    rows.forEach(function (row) {
      var line = document.createElement("div");
      line.className = "log-line";
      line.appendChild(document.createTextNode(row[0] + ": "));
      line.appendChild(badge(row[1], row[2]));
      host.appendChild(line);
    });
    var failing = (health.ci && health.ci.failing) || [];
    failing.forEach(function (run) {
      var item = document.createElement("div");
      item.className = "muted";
      item.textContent = "↳ " + run.workflow + " #" + run.run_number;
      host.appendChild(item);
    });
  }

  function renderEvents(events) {
    var host = document.getElementById("events");
    host.innerHTML = "";
    if (!events || !events.length) {
      var empty = document.createElement("li");
      empty.className = "muted";
      empty.textContent = "no recent events";
      host.appendChild(empty);
      return;
    }
    events.forEach(function (event) {
      var li = document.createElement("li");
      li.textContent = (event.time || "").replace("T", " ").replace("Z", " UTC") +
        " | " + event.type + " | " + event.repo;
      host.appendChild(li);
    });
  }

  function render(data) {
    text("meta", "generated " + (data.generated_at || "unknown") + " · " + data.owner + "/" + data.repo);
    var analytics = data.analytics || {};
    var health = data.health || {};
    text("score", health.score != null ? health.score + "/100" : "–");
    text("score-note", "repo health");
    text("total", analytics.total_contributions != null ? String(analytics.total_contributions) : "–");
    text("total-note", "commits attributed");
    text("streak", analytics.streaks ? analytics.streaks.current + "d" : "–");
    text("streak-note", analytics.streaks ? "longest " + analytics.streaks.longest + "d" : "");
    var openIssues = health.open_issues != null ? health.open_issues : "–";
    var openPrs = health.open_pull_requests != null ? health.open_pull_requests : "–";
    text("open", openIssues + " / " + openPrs);
    renderHeatmap(data.heatmap || analytics.heatmap);
    renderHealth(health);
    renderEvents(data.recent_events);
    text("log", data.activity_file || "no activity log");
  }

  fetch("data.json", { cache: "no-store" })
    .then(function (response) {
      if (!response.ok) throw new Error("HTTP " + response.status);
      return response.json();
    })
    .then(render)
    .catch(function (error) {
      text("meta", "failed to load data.json (" + error.message + ")");
    });
})();
