/** @odoo-module **/

import { Component } from "@odoo/owl";
import { useService } from "@web/core/utils/hooks";

// Medidas de la imagen (en px lógicos; se dibuja al doble para que se lea bien en el celular)
const IMG = {
    ancho: 1100,
    escala: 2,
    margen: 32,
    encabezado: 112,
    banda: 52,
    thead: 28,
    fila: 30,
    separacion: 18,
    fuente: '"Segoe UI", Roboto, Arial, sans-serif',
    tinta: "#1c1a17",
    tenue: "#77716a",
    linea: "#e4dfd6",
    papel: "#f5f3ee",
    tarjeta: "#fffdf9",
    acento: "#0f766e",
};

/**
 * Mini reporte para que dirección autorice una compra: los renglones de dtm.compras.realizado
 * que se le pasan (lo visible en Compras) agrupados por orden (OT/NPI/Requi), con el total de
 * cada orden y el total general. Se puede descargar como JPG o copiar como imagen para mandarlo
 * por WhatsApp; la imagen se dibuja con Canvas (sin librerías), con los mismos datos.
 */
export class ReporteProyectosModal extends Component {
    setup() {
        this.notification = useService("notification");
        this.puedeCopiar = Boolean(window.ClipboardItem && navigator.clipboard && navigator.clipboard.write);
        this.fecha = new Date().toLocaleDateString("es-MX", { day: "2-digit", month: "long", year: "numeric" });
    }

    get proyectos() {
        const proyectos = new Map();
        for (const r of this.props.renglones) {
            const clave = `${r.tipo}|${r.folio}`;
            let proyecto = proyectos.get(clave);
            if (!proyecto) {
                proyecto = {
                    clave,
                    orden: `${r.tipo || "—"} ${r.folio || ""}`.trim(),
                    cliente: r.cliente || (r.requi ? "Material de producción" : "Sin cliente"),
                    proyecto: r.proyecto || (r.requi ? "Requisición" : "Sin nombre de proyecto"),
                    tipo: r.tipo,
                    folio: r.folio,
                    renglones: [],
                    total: 0,
                };
                proyectos.set(clave, proyecto);
            }
            proyecto.renglones.push(r);
            proyecto.total += r.costo || 0;
        }
        const numero = (folio) => Number(folio) || 0;
        const lista = [...proyectos.values()].sort(
            (a, b) => (a.tipo || "").localeCompare(b.tipo || "", "es") || numero(a.folio) - numero(b.folio)
        );
        for (const p of lista) {
            p.renglones.sort((a, b) => (a.nombre || "").localeCompare(b.nombre || "", "es"));
        }
        return lista;
    }

    get total() {
        return this.props.renglones.reduce((s, r) => s + (r.costo || 0), 0);
    }

    /** 'N/A' es lo que pone el sistema cuando todavía no hay orden de compra. */
    ordenCompra(renglon) {
        const texto = (renglon.orden_compra || "").trim();
        return texto && texto.toUpperCase() !== "N/A" ? texto : "Sin O.C.";
    }

    formatoMoneda(valor) {
        return (valor || 0).toLocaleString("es-MX", { style: "currency", currency: "MXN" });
    }

    // ------------------------------------------------------------------ Imagen
    dibujar() {
        const proyectos = this.proyectos;
        const filas = proyectos.reduce((s, p) => s + p.renglones.length, 0);
        const alto = IMG.encabezado
            + proyectos.length * (IMG.banda + IMG.thead + IMG.separacion) + filas * IMG.fila;

        const canvas = document.createElement("canvas");
        canvas.width = IMG.ancho * IMG.escala;
        canvas.height = alto * IMG.escala;
        const ctx = canvas.getContext("2d");
        ctx.scale(IMG.escala, IMG.escala);
        ctx.textBaseline = "middle";

        const texto = (valor, x, y, { tam = 13, peso = 400, color = IMG.tinta, alinear = "left", max = 0 } = {}) => {
            ctx.font = `${peso} ${tam}px ${IMG.fuente}`;
            ctx.fillStyle = color;
            ctx.textAlign = alinear;
            let cadena = String(valor ?? "");
            if (max && ctx.measureText(cadena).width > max) {
                while (cadena.length > 1 && ctx.measureText(cadena + "…").width > max) {
                    cadena = cadena.slice(0, -1);
                }
                cadena += "…";
            }
            ctx.fillText(cadena, x, y);
        };
        const linea = (y, color = IMG.linea) => {
            ctx.fillStyle = color;
            ctx.fillRect(IMG.margen, y, IMG.ancho - IMG.margen * 2, 1);
        };

        // Fondo y encabezado con el total general a la derecha
        const derecha = IMG.ancho - IMG.margen;
        ctx.fillStyle = IMG.tarjeta;
        ctx.fillRect(0, 0, IMG.ancho, alto);
        ctx.fillStyle = IMG.acento;
        ctx.fillRect(0, 0, IMG.ancho, 5);
        texto("DISEÑO Y TRANSFORMACIONES METÁLICAS", IMG.margen, 32, { tam: 11, peso: 600, color: IMG.tenue });
        texto("Reporte de compra por proyecto", IMG.margen, 60, { tam: 24, peso: 700 });
        texto(this.fecha, IMG.margen, 88, { tam: 13, color: IMG.tenue });
        texto("TOTAL DE LA COMPRA", derecha, 32, { tam: 11, peso: 600, color: IMG.tenue, alinear: "right" });
        texto(this.formatoMoneda(this.total), derecha, 62, { tam: 28, peso: 700, alinear: "right" });
        texto(`${proyectos.length} orden(es) · ${filas} material(es)`, derecha, 88, { tam: 13, color: IMG.tenue, alinear: "right" });

        // Columnas: Material | Cant. | Diseñador | P. unit. | Total | O.C.
        const x = IMG.margen + 12;
        const columnas = {
            material: { x, max: 410 },
            cantidad: { x: x + 470, alinear: "right" },
            disenador: { x: x + 490, max: 170 },
            unitario: { x: x + 770, alinear: "right" },
            total: { x: x + 880, alinear: "right" },
            oc: { x: x + 900, max: 120 },
        };

        let y = IMG.encabezado;
        for (const p of proyectos) {
            // Banda de la orden: folio, cliente y proyecto; total de la orden a la derecha
            ctx.fillStyle = IMG.papel;
            ctx.fillRect(IMG.margen, y, IMG.ancho - IMG.margen * 2, IMG.banda);
            ctx.fillStyle = IMG.acento;
            ctx.fillRect(IMG.margen, y, 4, IMG.banda);
            texto(p.orden, x, y + 18, { tam: 15, peso: 700, color: IMG.acento });
            ctx.font = `700 15px ${IMG.fuente}`;
            const despues = x + ctx.measureText(p.orden).width + 14;
            texto(p.cliente, despues, y + 18, { tam: 15, peso: 600, max: 640 - despues });
            texto(p.proyecto, x, y + 38, { tam: 12, color: IMG.tenue, max: 620 });
            texto(this.formatoMoneda(p.total), derecha - 12, y + 26, { tam: 17, peso: 700, alinear: "right" });
            y += IMG.banda;

            const cabeza = { tam: 10, peso: 600, color: IMG.tenue };
            const yh = y + IMG.thead / 2;
            texto("MATERIAL", columnas.material.x, yh, cabeza);
            texto("CANT.", columnas.cantidad.x, yh, { ...cabeza, alinear: "right" });
            texto("DISEÑADOR", columnas.disenador.x, yh, cabeza);
            texto("P. UNIT.", columnas.unitario.x, yh, { ...cabeza, alinear: "right" });
            texto("TOTAL", columnas.total.x, yh, { ...cabeza, alinear: "right" });
            texto("O.C.", columnas.oc.x, yh, cabeza);
            y += IMG.thead;

            for (const r of p.renglones) {
                linea(y);
                const yf = y + IMG.fila / 2;
                const oc = this.ordenCompra(r);
                texto(r.nombre, columnas.material.x, yf, { max: columnas.material.max });
                texto(r.cantidad, columnas.cantidad.x, yf, { alinear: "right" });
                texto(r.disenador || "—", columnas.disenador.x, yf, { max: columnas.disenador.max, color: IMG.tenue });
                texto(this.formatoMoneda(r.unitario), columnas.unitario.x, yf, { alinear: "right" });
                texto(this.formatoMoneda(r.costo), columnas.total.x, yf, { peso: 600, alinear: "right" });
                texto(oc, columnas.oc.x, yf, { max: columnas.oc.max, color: oc === "Sin O.C." ? IMG.tenue : IMG.tinta });
                y += IMG.fila;
            }
            y += IMG.separacion;
        }

        return canvas;
    }

    imagen(tipo) {
        return new Promise((resolve, reject) => {
            this.dibujar().toBlob((blob) => (blob ? resolve(blob) : reject(new Error("Canvas vacío"))), tipo, 0.92);
        });
    }

    async descargar() {
        try {
            const url = URL.createObjectURL(await this.imagen("image/jpeg"));
            const enlace = document.createElement("a");
            enlace.href = url;
            enlace.download = `reporte-compra-${new Date().toISOString().slice(0, 10)}.jpg`;
            enlace.click();
            setTimeout(() => URL.revokeObjectURL(url), 1000);
        } catch (error) {
            console.error("Error al generar el JPG del reporte", error);
            this.notification.add("No se pudo generar la imagen.", { type: "danger" });
        }
    }

    /** El portapapeles solo acepta PNG; se pega directo en WhatsApp Web/Escritorio. */
    async copiar() {
        try {
            await navigator.clipboard.write([new ClipboardItem({ "image/png": this.imagen("image/png") })]);
            this.notification.add("Imagen copiada: pégala en WhatsApp con Ctrl+V.", { type: "success" });
        } catch (error) {
            console.error("Error al copiar el reporte", error);
            this.notification.add("No se pudo copiar la imagen; usa Descargar JPG.", { type: "danger" });
        }
    }
}
ReporteProyectosModal.template = "dtm_compras.reporte_proyectos_modal";
ReporteProyectosModal.props = {
    renglones: Array,
    onClose: Function,
};
