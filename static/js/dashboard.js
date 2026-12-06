// Render the server-provided bill values; calculations stay in Python.
document.addEventListener("DOMContentLoaded", () => {
  const canvas = document.getElementById("usage-chart");
  const data = window.billChartData;
  if (!canvas || !data || typeof Chart === "undefined") return;

  new Chart(canvas, {
    type: "bar",
    data: {
      labels: data.labels,
      datasets: [{
        label: "Units consumed",
        data: data.values,
        backgroundColor: "rgba(23, 105, 210, 0.72)",
        borderColor: "#1769d2",
        borderWidth: 1,
        borderRadius: 7,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: { legend: { display: false } },
      scales: {
        x: { ticks: { autoSkip: true, maxRotation: 0 } },
        y: { beginAtZero: true, title: { display: true, text: "Units" } },
      },
    },
  });
});
