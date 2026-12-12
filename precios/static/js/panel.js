// JavaScript de presentación del panel privado (estilo SB Admin 2 sobre Bootstrap 5).
// Va en un archivo aparte porque la política CSP bloquea el JavaScript dentro del HTML.
// No cambia datos: solo muestra/oculta el menú, ordena tablas y dibuja gráficos
// con datos que ya están en la página (atributos data-*).

document.addEventListener("DOMContentLoaded", function () {
  const sidebar = document.getElementById("accordionSidebar");

  // 1) Contraer el menú lateral. En escritorio deja solo los íconos (y se recuerda);
  //    en celular el botón de la barra superior lo oculta o lo muestra.
  const esCelular = function () { return window.matchMedia("(max-width: 767.98px)").matches; };
  try {
    if (localStorage.getItem("menuContraido") === "1") { sidebar.classList.add("toggled"); }
  } catch (e) { /* sin almacenamiento: se ignora */ }

  document.querySelectorAll("[data-alternar-menu]").forEach(function (boton) {
    boton.addEventListener("click", function () {
      if (esCelular()) {
        sidebar.classList.toggle("oculta");
        boton.setAttribute("aria-expanded", String(!sidebar.classList.contains("oculta")));
        return;
      }
      sidebar.classList.toggle("toggled");
      boton.setAttribute("aria-expanded", String(!sidebar.classList.contains("toggled")));
      try { localStorage.setItem("menuContraido", sidebar.classList.contains("toggled") ? "1" : "0"); } catch (e) { /* */ }
    });
  });

  // 2) Ordenar tablas al hacer clic en un encabezado con data-ordenar="texto|numero".
  //    El valor numérico se toma de data-valor de la celda (si existe).
  document.querySelectorAll("th[data-ordenar]").forEach(function (th) {
    th.tabIndex = 0;
    const ordenar = function () {
      const tabla = th.closest("table");
      const cuerpo = tabla.tBodies[0];
      const indice = Array.prototype.indexOf.call(th.parentNode.children, th);
      const filas = Array.from(cuerpo.rows).filter(function (f) { return f.cells.length > indice; });
      if (filas.length < 2) { return; }
      const asc = th.getAttribute("aria-sort") !== "ascending";
      tabla.querySelectorAll("th[data-ordenar]").forEach(function (o) { o.removeAttribute("aria-sort"); });
      th.setAttribute("aria-sort", asc ? "ascending" : "descending");
      const valor = function (fila) {
        const celda = fila.cells[indice];
        if (th.dataset.ordenar === "numero") {
          const n = parseFloat(celda.dataset.valor);
          return isNaN(n) ? -Infinity : n;
        }
        return celda.textContent.trim().toLowerCase();
      };
      filas.sort(function (a, b) {
        const va = valor(a), vb = valor(b);
        const r = typeof va === "number" ? va - vb : va.localeCompare(vb, "es");
        return asc ? r : -r;
      });
      filas.forEach(function (f) { cuerpo.appendChild(f); });
    };
    th.addEventListener("click", ordenar);
    th.addEventListener("keydown", function (e) {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); ordenar(); }
    });
  });

  // 3) Gráficos con Chart.js (archivo local). Solo se dibujan si hay datos.
  if (typeof Chart === "undefined") { return; }
  const reducido = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  Chart.defaults.font.family = "Nunito, -apple-system, 'Segoe UI', Roboto, Arial, sans-serif";
  Chart.defaults.color = "#858796";
  if (reducido) { Chart.defaults.animation = false; }
  const clp = function (v) { return "$" + Math.round(v).toLocaleString("es-CL"); };
  const colores = ["#4e73df", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#6a4ce2"];

  // 3a) Historial de precios (detalle de producto): una línea por competidor
  //     + línea punteada con el precio propio.
  const lienzoHistorial = document.getElementById("grafico-historial");
  if (lienzoHistorial) {
    const filas = document.querySelectorAll("#tabla-historial tbody tr[data-total]");
    const porCompetidor = {};
    filas.forEach(function (f) {
      const nombre = f.dataset.competidor;
      (porCompetidor[nombre] = porCompetidor[nombre] || []).push({ x: f.dataset.fecha, y: parseFloat(f.dataset.total) });
    });
    const nombres = Object.keys(porCompetidor);
    if (nombres.length) {
      // Eje X numérico (milisegundos): respeta la distancia real entre capturas.
      const ms = function (d) { return new Date(d.replace(" ", "T")).getTime(); };
      const fecha = function (v) {
        const d = new Date(v), dos = function (n) { return String(n).padStart(2, "0"); };
        return dos(d.getDate()) + "-" + dos(d.getMonth() + 1) + " " + dos(d.getHours()) + ":" + dos(d.getMinutes());
      };
      const series = nombres.map(function (nombre, i) {
        const puntos = porCompetidor[nombre].map(function (p) { return { x: ms(p.x), y: p.y }; })
          .sort(function (a, b) { return a.x - b.x; });
        return {
          label: nombre, data: puntos,
          borderColor: colores[i % colores.length], backgroundColor: colores[i % colores.length],
          borderWidth: 2, pointRadius: 4, pointHoverRadius: 6, pointBorderColor: "#fff", pointBorderWidth: 2, tension: 0, clip: false,
        };
      });
      const todos = [].concat.apply([], series.map(function (s) { return s.data.map(function (p) { return p.x; }); }));
      const minX = Math.min.apply(null, todos), maxX = Math.max.apply(null, todos);
      const propio = parseFloat(lienzoHistorial.dataset.precioPropio);
      if (!isNaN(propio)) {
        series.push({
          label: "Precio propio", data: [{ x: minX, y: propio }, { x: maxX, y: propio }],
          borderColor: "#5a5c69", backgroundColor: "#5a5c69", borderDash: [6, 4], borderWidth: 2, pointRadius: 0,
        });
      }
      new Chart(lienzoHistorial, {
        type: "line",
        data: { datasets: series },
        options: {
          maintainAspectRatio: false,
          interaction: { mode: "nearest", intersect: false },
          layout: { padding: { left: 6, right: 14, top: 6 } },
          scales: {
            x: { type: "linear", min: minX, max: maxX, grid: { display: false }, ticks: { callback: fecha, maxTicksLimit: 6 } },
            y: { grid: { color: "#eaecf4" }, border: { display: false }, ticks: { callback: clp, maxTicksLimit: 6 } },
          },
          plugins: {
            legend: { position: "bottom", labels: { usePointStyle: true, boxWidth: 8, padding: 16 } },
            tooltip: { callbacks: {
              title: function (c) { return c.length ? fecha(c[0].parsed.x) : ""; },
              label: function (c) { return " " + c.dataset.label + ": " + clp(c.parsed.y); },
            } },
          },
        },
      });
      lienzoHistorial.closest("[data-grafico]").hidden = false;
    }
  }

  // 3b) Dashboard: mayor brecha por producto (barras horizontales).
  //     Rojo = supera el umbral, amarillo = competidor más barato, verde = sin riesgo.
  const lienzoBrechas = document.getElementById("grafico-brechas");
  if (lienzoBrechas) {
    const filas = Array.from(document.querySelectorAll("#tabla-productos tbody tr[data-brecha]"));
    if (filas.length) {
      const color = function (f) {
        if (f.dataset.riesgo === "1") { return "#e74a3b"; }
        return parseFloat(f.dataset.brecha) > 0 ? "#f6c23e" : "#1cc88a";
      };
      new Chart(lienzoBrechas, {
        type: "bar",
        data: {
          labels: filas.map(function (f) { return f.dataset.nombre; }),
          datasets: [{
            label: "Mayor brecha (%)", data: filas.map(function (f) { return parseFloat(f.dataset.brecha); }),
            backgroundColor: filas.map(color), borderRadius: 4, maxBarThickness: 22,
          }],
        },
        options: {
          indexAxis: "y", maintainAspectRatio: false,
          scales: {
            x: { grid: { color: "#eaecf4" }, border: { display: false }, ticks: { callback: function (v) { return v + " %"; } } },
            y: { grid: { display: false } },
          },
          plugins: {
            legend: { display: false },
            tooltip: { callbacks: { label: function (c) { return " Brecha: " + c.parsed.x.toFixed(2).replace(".", ",") + " %"; } } },
          },
        },
      });
      lienzoBrechas.closest("[data-grafico]").hidden = false;
    }
  }
});
