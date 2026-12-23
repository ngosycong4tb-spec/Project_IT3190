"use strict";

const byId = (id) => document.getElementById(id);
const form = byId("forecast-form");
const button = byId("run");
const chart = byId("chart");
const tooltip = byId("tooltip");
const period = byId("period");
const fmt = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 2 });
const sources = {
  persistence: "Giữ nguyên PM2.5",
  ensemble: "Trung bình A và B",
  A: "Mô hình A",
  seasonal: "Mức theo mùa",
};
let result;
let plot;

function localTime(value, withYear = true) {
  const [date, time] = value.split("T");
  const shortDate = date.slice(5).split("-").reverse().join("/");
  return `${time} · ${shortDate}${withYear ? `/${date.slice(0, 4)}` : ""}`;
}

async function getJSON(url) {
  const response = await fetch(url);
  const data = await response.json();
  if (!response.ok) throw new Error(data.error || "Không thể tải kết quả dự báo.");
  return data;
}

function setStatus(message, error = false) {
  const status = byId("status");
  status.textContent = message;
  status.classList.toggle("error", error);
}

function showPM(container, value) {
  const unit = document.createElement("small");
  unit.textContent = "µg/m³";
  container.replaceChildren(fmt.format(value), unit);
}

function showLevel(container, row) {
  const dot = document.createElement("i");
  dot.style.backgroundColor = row.color;
  dot.setAttribute("aria-hidden", "true");
  container.replaceChildren(dot, row.level);
}

function visibleRows() {
  if (period.value === "later") return result.rows.filter((row) => row.horizon_h > 72);
  return result.rows.slice(0, Number(period.value));
}

function renderTable() {
  const rows = visibleRows();
  const elements = rows.map((row) => {
    const tr = document.createElement("tr");
    const values = [`+${row.horizon_h} giờ`, localTime(row.target_time_local), fmt.format(row.pm25), row.aqi, row.level, sources[row.source]];
    for (const value of values) tr.insertCell().textContent = value;
    const level = document.createElement("span");
    level.className = "level";
    showLevel(level, row);
    tr.cells[4].replaceChildren(level);
    return tr;
  });
  byId("rows").replaceChildren(...elements);
  byId("rows-count").textContent = `${rows.length} / ${result.rows.length} mốc · Giờ Hà Nội (UTC+7)`;
}

function drawChart(hovered = -1) {
  const rows = result.rows;
  const w = chart.clientWidth;
  const h = chart.clientHeight;
  const dpr = window.devicePixelRatio || 1;
  chart.width = Math.round(w * dpr);
  chart.height = Math.round(h * dpr);
  const ctx = chart.getContext("2d");
  ctx.scale(dpr, dpr);
  const left = 39;
  const top = 26;
  const bottom = h - 29;
  const right = w - 15;
  const peak = Math.max(...rows.map((row) => row.pm25));
  const ceiling = Math.max(20, Math.ceil(peak / 20) * 20 + 20);
  const x = (i) => left + (right - left) * i / (rows.length - 1);
  const y = (v) => bottom - (bottom - top) * v / ceiling;
  plot = { left, right, rowCount: rows.length };

  ctx.fillStyle = "#f5f4fb";
  ctx.fillRect(x(71.5), top, right - x(71.5), bottom - top);
  ctx.font = "12px Segoe UI, sans-serif";
  ctx.fillStyle = "#4e6769";
  ctx.fillText("µg/m³", 0, 14);
  ctx.strokeStyle = "#dce7e3";
  ctx.textAlign = "right";
  for (let v = 0; v <= ceiling; v += ceiling / 4) {
    ctx.beginPath();
    ctx.moveTo(left, y(v));
    ctx.lineTo(right, y(v));
    ctx.stroke();
    ctx.fillText(fmt.format(v), left - 7, y(v) + 4);
  }
  ctx.textAlign = "center";
  for (let i = 0; i < rows.length; i += w < 550 ? 48 : 24) {
    const dateLabel = rows[i].target_time_local.slice(5, 10).split("-").reverse().join("/");
    ctx.fillText(dateLabel, x(i), h - 7);
  }

  function line(start, end, color, dash) {
    ctx.strokeStyle = color;
    ctx.lineWidth = 2.4;
    ctx.lineJoin = "round";
    ctx.setLineDash(dash);
    ctx.beginPath();
    ctx.moveTo(x(start), y(rows[start].pm25));
    for (let i = start + 1; i < end; i++) ctx.lineTo(x(i), y(rows[i].pm25));
    ctx.stroke();
  }
  line(0, 72, "#126d58", []);
  line(72, rows.length, "#63619e", [5, 4]);

  if (hovered >= 0) {
    ctx.strokeStyle = "#768c89";
    ctx.lineWidth = 1;
    ctx.setLineDash([3, 3]);
    ctx.beginPath();
    ctx.moveTo(x(hovered), top);
    ctx.lineTo(x(hovered), bottom);
    ctx.stroke();
    ctx.setLineDash([]);
    ctx.fillStyle = "#153a3d";
    ctx.beginPath();
    ctx.arc(x(hovered), y(rows[hovered].pm25), 3.8, 0, Math.PI * 2);
    ctx.fill();
  }
}

function render() {
  const first = result.rows[0];
  const peak = result.rows.slice(0, 72).reduce((best, row) => row.pm25 > best.pm25 ? row : best, first);
  showPM(byId("pm-first"), first.pm25);
  byId("pm-date").textContent = localTime(first.target_time_local);
  byId("aqi-first").textContent = first.aqi;
  showLevel(byId("level-first"), first);
  showPM(byId("pm-peak"), peak.pm25);
  byId("peak-date").textContent = `+${peak.horizon_h} giờ · ${localTime(peak.target_time_local)}`;
  byId("chart-caption").textContent = `Phát dự báo lúc ${localTime(result.issued_at_local)} · EPA ${result.standard}`;
  byId("near-legend").textContent = result.mode === "demo" ? "Giữ nguyên" : "Mô hình (giờ 1–72)";
  byId("results").hidden = false;
  renderTable();
  drawChart();
}

async function runForecast() {
  const query = new URLSearchParams({
    at: `${byId("date").value}T${byId("hour").value}:00`,
    mode: byId("mode").value,
    standard: byId("standard").value,
  });
  setStatus("Đang tính dự báo…");
  button.disabled = true;
  byId("results").hidden = true;
  try {
    result = await getJSON(`/api/forecast?${query}`);
    render();
    setStatus(result.mode === "demo"
      ? "Demo · Giữ nguyên PM2.5 ở giờ đã chọn cho 72 giờ đầu. Ngày 4–7 dùng trung vị theo tháng và giờ."
      : "Mô hình TV3 · Kết hợp A và B đến +42 giờ, dùng A đến +72 giờ. Ngày 4–7 dùng trung vị theo tháng và giờ.");
  } catch (error) {
    setStatus(error.message, true);
  } finally {
    button.disabled = false;
  }
}

function downloadCSV() {
  const fields = ["issued_at_local", "mode", "epa_standard", "horizon_h", "target_time_local", "pm25", "aqi", "level", "color", "source"];
  const escape = (value) => `"${String(value).replaceAll('"', '""')}"`;
  const lines = visibleRows().map((row) => fields.map((field) => escape({
    ...row, issued_at_local: result.issued_at_local, mode: result.mode, epa_standard: result.standard,
  }[field])).join(","));
  const blob = new Blob(["\ufeff", [fields.join(","), ...lines].join("\r\n")], { type: "text/csv;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = `du_bao_pm25_${result.issued_at_local.replaceAll(":", "-")}.csv`;
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

form.addEventListener("submit", (event) => { event.preventDefault(); runForecast(); });
period.addEventListener("change", renderTable);
byId("download").addEventListener("click", downloadCSV);
chart.addEventListener("pointermove", (event) => {
  if (!plot) return;
  const { left, right, rowCount } = plot;
  const index = Math.max(0, Math.min(rowCount - 1, Math.round((event.offsetX - left) / (right - left) * (rowCount - 1))));
  const row = result.rows[index];
  drawChart(index);
  tooltip.textContent = `${localTime(row.target_time_local, false)} | ${fmt.format(row.pm25)} µg/m³ | AQI ${row.aqi}`;
  tooltip.hidden = false;
  tooltip.style.left = `${Math.max(0, Math.min(event.offsetX + 10, chart.clientWidth - tooltip.offsetWidth))}px`;
});
chart.addEventListener("pointerleave", () => { tooltip.hidden = true; drawChart(); });
new ResizeObserver(() => { if (!byId("results").hidden) drawChart(); }).observe(byId("graph"));

async function start() {
  try {
    const data = await getJSON("/api/config");
    const date = byId("date");
    const hour = byId("hour");
    date.min = data.first.slice(0, 10);
    date.max = data.last.slice(0, 10);
    date.value = data.default.slice(0, 10);
    byId("date-range").textContent = `Khoảng chạy lại: ${localTime(data.first)} đến ${localTime(data.last)}.`;
    for (let i = 0; i < 24; i++) {
      const value = String(i).padStart(2, "0");
      hour.add(new Option(`${value}:00`, value));
    }
    hour.value = data.default.slice(11, 13);
    const updateHours = () => {
      for (const option of hour.options) {
        const at = `${date.value}T${option.value}:00`;
        option.disabled = at < data.first || at > data.last;
      }
      if (hour.selectedOptions[0]?.disabled) {
        hour.value = [...hour.options].find((option) => !option.disabled)?.value || "";
      }
    };
    date.addEventListener("change", updateHours);
    updateHours();
    if (data.has_models) {
      const mode = byId("mode");
      mode.replaceChildren(new Option("Mô hình TV3", "model"));
      mode.value = "model";
    }
    await runForecast();
  } catch (error) {
    setStatus(error.message, true);
  }
}

start();
