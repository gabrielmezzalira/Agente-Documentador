"""Google Calendar de mentira: um só evento, visto por quem o criou e por quem foi convidado.

Imita o que a agenda usa: cópia por pessoa (`self`), séries com ocorrências e exceções,
PATCH parcial em que `null` apaga o campo e lista de convidados que substitui a anterior.
"""
import copy
import re
import time
from datetime import date, datetime, timedelta

import jwt

from services.google_agenda import ConexaoExpirada, ErroGoogle


def id_token(email="pessoa@citi.org.br", hd="citi.org.br", **campos) -> str:
    dados = {"iss": "https://accounts.google.com", "aud": "cid", "exp": time.time() + 600, "sub": "1", "email": email,
             "email_verified": True, **({"hd": hd} if hd else {}), **campos}
    return jwt.encode(dados, "assinatura-que-ninguem-confere-aqui", algorithm="HS256")


def _dt(p):
    return datetime.fromisoformat(p.get("dateTime") or p["date"]).replace(tzinfo=None)


def _mover(p, delta):
    if p.get("date"):
        return {"date": (date.fromisoformat(p["date"]) + delta).isoformat()}
    return {**p, "dateTime": (_dt(p) + delta).isoformat() + "-03:00"}


class FakeGoogle:
    def __init__(self):
        self.eventos: dict[str, dict] = {}
        self.excecoes: dict[str, dict] = {}
        self.chamadas: list[tuple] = []
        self.falhas: dict[str, Exception] = {}  # e-mail -> erro ao usar a agenda

    def por(self, email, **campos):
        """Evento criado direto no Google, fora do DocuData."""
        return self._inserir(email, {"summary": "Sem nome", **campos})

    def _inserir(self, email, corpo):
        i = f"ev{len(self.eventos) + 1}"
        ev = {"id": i, "iCalUID": f"{i}@google.com", "status": "confirmed", "organizer": {"email": email}, **copy.deepcopy(corpo)}
        for k in ("start", "end"):
            if ev[k].get("dateTime") and len(ev[k]["dateTime"]) == 19:
                ev[k]["dateTime"] += "-03:00"
        self._meet(ev)
        self.eventos[i] = ev
        return ev

    @staticmethod
    def _meet(ev):
        if ev.get("conferenceData"):
            ev["hangoutLink"] = "https://meet.google.com/abc-defg-hij"
        else:
            ev.pop("conferenceData", None)
            ev.pop("hangoutLink", None)

    def _copia(self, ev, email):
        c = copy.deepcopy(ev)
        if c["organizer"]["email"] == email:
            c["organizer"]["self"] = True
        for a in c.get("attendees", []):
            a.setdefault("responseStatus", "needsAction")
            if a["email"] == email:
                a["self"] = True
        return c

    def _ve(self, ev, email):
        return ev["organizer"]["email"] == email or any(a["email"] == email for a in ev.get("attendees", []))

    def _ocorrencias(self, ev, ate):
        if not ev.get("recurrence"):
            return [ev]
        regra = ev["recurrence"][0]
        passo = 1 if "DAILY" in regra or "BYDAY" in regra else 7 * (2 if "INTERVAL=2" in regra else 1)
        m = re.search(r"UNTIL=(\d{8})(T\d{6}Z)?", regra)
        fim = ate
        if m:  # com horário, o limite vem em UTC: três horas à frente
            fim = min(ate, datetime.strptime(m[0][6:], "%Y%m%dT%H%M%SZ") - timedelta(hours=3) if m[2]
                      else datetime.strptime(m[1], "%Y%m%d") + timedelta(days=1))
        saida, delta = [], timedelta()
        while _dt(ev["start"]) + delta < fim:
            ini = _mover(ev["start"], delta)
            if "BYDAY" not in regra or _dt(ini).weekday() < 5:
                i = f"{ev['id']}_{_dt(ini):%Y%m%d}"
                base = {k: v for k, v in ev.items() if k != "recurrence"}
                saida.append({**base, "id": i, "recurringEventId": ev["id"], "originalStartTime": ini,
                              "start": ini, "end": _mover(ev["end"], delta), **self.excecoes.get(i, {})})
            delta += timedelta(days=passo)
        return saida

    def _achar(self, i):
        if i in self.eventos:
            return self.eventos[i]
        mae = self.eventos.get(i.split("_")[0])
        achado = next((o for o in self._ocorrencias(mae, datetime(2100, 1, 1)) if o["id"] == i), None) if mae and "_" in i else None
        if not achado:
            raise ErroGoogle(404, "notFound")
        return achado

    def chamar(self, conexao, metodo, evento_id="", params=None, corpo=None):
        email = conexao["google_email"]
        self.chamadas.append((email, metodo, evento_id, params, corpo))
        if conexao.get("expirada_em"):
            raise ConexaoExpirada
        if email in self.falhas:
            raise self.falhas[email]
        if metodo == "GET" and not evento_id:
            de, ate = (datetime.fromisoformat(params[k]).replace(tzinfo=None) for k in ("timeMin", "timeMax"))
            return {"items": [self._copia(o, email) for ev in self.eventos.values() if self._ve(ev, email)
                              for o in self._ocorrencias(ev, ate) if _dt(o["end"]) > de and _dt(o["start"]) < ate
                              and o["status"] != "cancelled"]}
        if metodo == "POST":
            return self._copia(self._inserir(email, corpo), email)
        ev = self._achar(evento_id)
        if not self._ve(ev, email):
            raise ErroGoogle(404, "notFound")
        if metodo == "GET":
            return self._copia(ev, email)
        if metodo == "DELETE":
            corpo = {"status": "cancelled"}
        novo = {k: ({c: x for c, x in v.items() if x is not None} if isinstance(v, dict) else copy.deepcopy(v)) for k, v in corpo.items()}
        for k in ("start", "end"):
            if len(novo.get(k, {}).get("dateTime", "")) == 19:
                novo[k]["dateTime"] += "-03:00"
        if evento_id in self.eventos:
            ev.update(novo)
            self._meet(ev)
        else:
            self.excecoes.setdefault(evento_id, {}).update(novo)
        return self._copia(self._achar(evento_id), email)
