/* Instante en que se escribió el fixture de Options (options-copilot-harness y
   la superficie del shell en options-copilot-continuity.spec): superficie y
   análisis temporal fechados el 2026-10-04T12:00:00Z, con 47 días hasta el
   vencimiento 20261120. IvView calcula los días a vencimiento y el horizonte
   por defecto de las plantillas (primer vencimiento ≥ 30D) con la fecha actual,
   así que las pruebas fijan el reloj aquí (page.clock.setFixedTime) para que el
   arnés no cambie según el día en que se ejecutan. */
export const OPTIONS_FIXTURE_NOW = new Date("2026-10-04T12:00:00Z");
