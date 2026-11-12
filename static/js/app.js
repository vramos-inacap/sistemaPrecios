// JavaScript del sistema (sin librerías extra, solo JS del navegador).
// Va en un archivo aparte (no dentro del HTML) porque la política de seguridad
// Content-Security-Policy bloquea el JavaScript escrito directamente en las páginas.

document.addEventListener("DOMContentLoaded", function () {
  // 1) Pedir confirmación antes de enviar formularios peligrosos (ej. eliminar).
  //    Uso en HTML: <form data-confirmar="¿Seguro?">
  document.querySelectorAll("form[data-confirmar]").forEach(function (form) {
    form.addEventListener("submit", function (evento) {
      if (!confirm(form.dataset.confirmar)) {
        evento.preventDefault();
      }
    });
  });

  // 2) Mostrar "cargando" y desactivar el botón mientras se procesa
  //    (evita que se ejecute la extracción dos veces por doble clic).
  //    Uso en HTML: <form data-cargando="Texto mientras carga">
  document.querySelectorAll("form[data-cargando]").forEach(function (form) {
    form.addEventListener("submit", function () {
      const boton = form.querySelector("button");
      const spinner = document.createElement("span");
      spinner.className = "spinner-border spinner-border-sm me-1";
      spinner.setAttribute("aria-hidden", "true");
      boton.disabled = true;
      boton.replaceChildren(spinner, form.dataset.cargando); // texto seguro, sin innerHTML
    });
  });

  // 3) Buscador: filtra las filas de una tabla mientras se escribe.
  //    Uso en HTML: <input data-filtrar="#id-de-la-tabla">
  document.querySelectorAll("input[data-filtrar]").forEach(function (input) {
    const tabla = document.querySelector(input.dataset.filtrar);
    input.addEventListener("input", function () {
      const texto = input.value.trim().toLowerCase();
      tabla.querySelectorAll("tbody tr").forEach(function (fila) {
        fila.hidden = !fila.textContent.toLowerCase().includes(texto);
      });
    });
  });
});
