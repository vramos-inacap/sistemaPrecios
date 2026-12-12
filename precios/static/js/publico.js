/* Comportamiento de las páginas públicas (inicio y login).
   Se carga en el <head> para marcar <html class="js"> antes de pintar la página:
   así los elementos que aparecen al hacer scroll no "parpadean". */
(function () {
  "use strict";
  document.documentElement.classList.add("js");

  var sinMovimiento = window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  document.addEventListener("DOMContentLoaded", function () {
    // 1. Aparición suave de las secciones al hacer scroll
    var elementos = document.querySelectorAll(".revelar");
    if (sinMovimiento || !("IntersectionObserver" in window)) {
      elementos.forEach(function (el) { el.classList.add("visible"); });
    } else {
      var observador = new IntersectionObserver(function (entradas) {
        entradas.forEach(function (entrada) {
          if (entrada.isIntersecting) {
            entrada.target.classList.add("visible");
            observador.unobserve(entrada.target);
          }
        });
      }, { threshold: 0.12, rootMargin: "0px 0px -40px 0px" });
      elementos.forEach(function (el) { observador.observe(el); });
    }

    // 2. Sombra en el menú cuando la página se desplaza
    var menu = document.querySelector(".menu-publico");
    if (menu) {
      var actualizar = function () { menu.classList.toggle("con-sombra", window.scrollY > 8); };
      window.addEventListener("scroll", actualizar, { passive: true });
      actualizar();
    }

    // 3. Mostrar u ocultar la contraseña en el login
    document.querySelectorAll("[data-ver-clave]").forEach(function (boton) {
      var campo = document.getElementById(boton.dataset.verClave);
      if (!campo) return;
      boton.addEventListener("click", function () {
        var oculta = campo.type === "password";
        campo.type = oculta ? "text" : "password";
        boton.setAttribute("aria-pressed", oculta ? "true" : "false");
        boton.setAttribute("aria-label", oculta ? "Ocultar contraseña" : "Mostrar contraseña");
        var icono = boton.querySelector("i");
        if (icono) {
          icono.classList.toggle("bi-eye", !oculta);
          icono.classList.toggle("bi-eye-slash", oculta);
        }
        campo.focus();
      });
    });
  });
})();
