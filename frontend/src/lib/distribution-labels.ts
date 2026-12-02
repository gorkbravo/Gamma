/** Colocación de las etiquetas de marcadores del histograma de distribución (Risk). */

export interface DistributionMarker {
  label: string;
  value: number | null | undefined;
  color: string;
}

/** Marcador que se puede dibujar: su valor ya es un número finito. */
export type PlottedMarker = DistributionMarker & { value: number };

/** Marcador con su etiqueta ya colocada: posición, anclaje y fila. */
export type PlacedMarkerLabel = PlottedMarker & {
  lineX: number;
  labelX: number;
  anchor: "start" | "end";
  row: number;
};

// Ancho medio de un carácter de la etiqueta (--text-sm, Instrument Sans) en píxeles.
// Medido en el navegador: "MC ES" 37 px y "MC VaR" 44 px (~7.4 px por carácter); se
// redondea hacia arriba para separar etiquetas con margen, no para maquetar texto.
const LABEL_CHAR_WIDTH = 7.5;
const LABEL_GAP = 4;
const LABEL_MIN_SPACING = 6;

/**
 * Coloca las etiquetas de los marcadores sin que se pisen ni crucen la línea de otro
 * marcador (GUA-20261105-10): VaR y ES suelen caer a pocos píxeles. Cada etiqueta va al lado
 * de su línea donde no cruza otra (a la derecha si puede), dentro del área del gráfico; si
 * aun así choca con una etiqueta ya colocada, baja a la siguiente fila libre.
 */
export function placeMarkerLabels(
  markers: Array<PlottedMarker & { lineX: number }>,
  plotRight: number,
  plotLeft = 0
): PlacedMarkerLabel[] {
  const lines = markers.map((marker) => marker.lineX);
  const crossesOtherLine = (left: number, right: number, ownLine: number) =>
    lines.some((lineX) => lineX !== ownLine && lineX >= left - 1 && lineX <= right + 1);
  const rowsRightEdge: number[] = [];
  return [...markers]
    .sort((left, right) => left.lineX - right.lineX)
    .map((marker) => {
      const labelWidth = marker.label.length * LABEL_CHAR_WIDTH;
      const startLeft = marker.lineX + LABEL_GAP;
      const endLeft = marker.lineX - LABEL_GAP - labelWidth;
      const startFits = startLeft + labelWidth <= plotRight;
      const endFits = endLeft >= plotLeft;
      let anchor: "start" | "end";
      if (startFits && !crossesOtherLine(startLeft, startLeft + labelWidth, marker.lineX)) {
        anchor = "start";
      } else if (endFits && !crossesOtherLine(endLeft, endLeft + labelWidth, marker.lineX)) {
        anchor = "end";
      } else {
        anchor = startFits ? "start" : "end";
      }
      const left = anchor === "start" ? startLeft : endLeft;
      let row = rowsRightEdge.findIndex((edge) => left >= edge + LABEL_MIN_SPACING);
      if (row === -1) {
        row = rowsRightEdge.length;
        rowsRightEdge.push(left + labelWidth);
      } else {
        rowsRightEdge[row] = Math.max(rowsRightEdge[row], left + labelWidth);
      }
      return {
        ...marker,
        labelX: anchor === "start" ? marker.lineX + LABEL_GAP : marker.lineX - LABEL_GAP,
        anchor,
        row
      };
    });
}
