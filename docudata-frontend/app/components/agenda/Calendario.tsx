"use client";
// A grade de dia, semana e mês, com criar, arrastar e esticar.
import type { DatesSetArg, EventContentArg, EventInput } from "@fullcalendar/core";
import ptBr from "@fullcalendar/core/locales/pt-br";
import dayGrid from "@fullcalendar/daygrid";
import interaction from "@fullcalendar/interaction";
import FullCalendar from "@fullcalendar/react";
import timeGrid from "@fullcalendar/timegrid";
import { useState } from "react";
import type { AgendaEvento, AgendaPeriodo } from "../../lib/api";
import { diaDe, momentoDe, somarDias, somarMinutos } from "./datas";

/** Do calendário para o servidor: aqui o fim do dia inteiro é o dia seguinte ao último. */
function periodoDe(inicio: Date, fim: Date | null, inteiro: boolean): AgendaPeriodo {
  if (inteiro) {
    const d = diaDe(inicio);
    return { dia_inteiro: true, inicio: `${d}T00:00`, fim: `${fim ? somarDias(diaDe(fim), -1) : d}T00:00` };
  }
  const i = momentoDe(inicio);
  return { dia_inteiro: false, inicio: i, fim: fim ? momentoDe(fim) : somarMinutos(i, 60) };
}

function Conteudo({ event, timeText }: EventContentArg) {
  // A prévia mostrada ao selecionar um horário ainda não tem pessoas.
  const projeto = event.extendedProps.projeto as string | undefined;
  const pessoas = (event.extendedProps.pessoas ?? []) as { nome: string; cor: string }[];
  return (
    <div className="agenda-evento" title={[event.title, projeto, pessoas.map((p) => p.nome).join(", ")].filter(Boolean).join(" · ")}>
      {timeText && <span className="agenda-hora">{timeText} </span>}
      <span>{event.title}</span>
      <span className="agenda-pessoas">
        {pessoas.map((p) => <i key={p.nome} style={{ background: p.cor }}>{p.nome.slice(0, 1).toUpperCase()}</i>)}
      </span>
    </div>
  );
}

export default function Calendario({ eventos, pode, pessoasDe, projetoDe, corDe, onPeriodo, onNovo, onAbrir, onMover }: {
  eventos: AgendaEvento[];
  /** Conta conectada: libera criar. */
  pode: boolean;
  pessoasDe: (e: AgendaEvento) => { nome: string; cor: string }[];
  /** Nome do projeto, quando a tela mostra mais de um. */
  projetoDe: (e: AgendaEvento) => string | undefined;
  corDe: (e: AgendaEvento) => string;
  onPeriodo: (de: string, ate: string) => void;
  onNovo: (p: AgendaPeriodo) => void;
  onAbrir: (e: AgendaEvento) => void;
  onMover: (e: AgendaEvento, p: AgendaPeriodo, desfazer: () => void) => void;
}) {
  // No celular, sete colunas de horas não cabem: abre no dia. A pessoa ainda pode trocar.
  const [estreita] = useState(() => typeof window !== "undefined" && window.matchMedia("(max-width: 700px)").matches);
  const itens: EventInput[] = eventos.map((e) => ({
    id: e.chave, title: e.titulo, allDay: e.dia_inteiro,
    start: e.dia_inteiro ? e.inicio.slice(0, 10) : e.inicio,
    end: e.dia_inteiro ? somarDias(e.fim, 1) : e.fim,
    editable: e.pode_editar, backgroundColor: `color-mix(in srgb, ${corDe(e)} 18%, var(--ds-surface))`, borderColor: corDe(e),
    textColor: "var(--ds-text)", extendedProps: { evento: e, pessoas: pessoasDe(e), projeto: projetoDe(e) },
  }));
  const mover = ({ event, revert }: { event: { start: Date | null; end: Date | null; allDay: boolean; extendedProps: Record<string, unknown> }; revert: () => void }) => {
    if (event.start) onMover(event.extendedProps.evento as AgendaEvento, periodoDe(event.start, event.end, event.allDay), revert);
  };
  return (
    <div className="agenda">
      <FullCalendar
        plugins={[dayGrid, timeGrid, interaction]} locale={ptBr} initialView={estreita ? "timeGridDay" : "timeGridWeek"} firstDay={1}
        headerToolbar={{ left: "prev,today,next", center: "title", right: "timeGridDay,timeGridWeek,dayGridMonth" }}
        buttonText={{ today: "Hoje", day: "Dia", week: "Semana", month: "Mês" }} allDayText="Dia inteiro"
        height={720} scrollTime="08:00:00" nowIndicator dayMaxEvents={3} navLinks slotDuration="00:30:00" snapDuration="00:15:00"
        defaultTimedEventDuration="01:00" forceEventDuration eventInteractive displayEventEnd={false} slotEventOverlap={false} longPressDelay={350}
        slotLabelFormat={{ hour: "2-digit", minute: "2-digit" }} eventTimeFormat={{ hour: "2-digit", minute: "2-digit" }}
        events={itens} eventContent={Conteudo}
        selectable={pode} selectMirror select={(s) => {
          s.view.calendar.unselect();
          // Clicar em um dia do mês marca às 9h, como no Google; arrastar vários dias marca o dia inteiro.
          const umDia = s.view.type === "dayGridMonth" && diaDe(s.end) === somarDias(diaDe(s.start), 1);
          if (umDia) return onNovo({ dia_inteiro: false, inicio: `${diaDe(s.start)}T09:00`, fim: `${diaDe(s.start)}T10:00` });
          const p = periodoDe(s.start, s.end, s.allDay);
          onNovo(!p.dia_inteiro && p.fim === somarMinutos(p.inicio, 15) ? { ...p, fim: somarMinutos(p.inicio, 60) } : p);
        }}
        eventClick={(c) => { c.jsEvent.preventDefault(); onAbrir(c.event.extendedProps.evento as AgendaEvento); }}
        eventDrop={mover} eventResize={mover}
        datesSet={(d: DatesSetArg) => onPeriodo(diaDe(d.start), somarDias(diaDe(d.end), -1))}
      />
    </div>
  );
}
