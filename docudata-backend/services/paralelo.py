"""Executa consultas independentes ao mesmo tempo.

Cada consulta ao Supabase espera a rede (cerca de 70 ms). Quando uma rota faz
várias que não dependem umas das outras, rodá-las em sequência soma as esperas;
em paralelo, vale só a mais lenta. As funções rodam em threads (o cliente
Supabase é síncrono e seguro para isso); a primeira exceção é relançada."""
from concurrent.futures import ThreadPoolExecutor
from typing import Callable


def em_paralelo(*funcoes: Callable[[], object]) -> list:
    if len(funcoes) == 1:
        return [funcoes[0]()]
    with ThreadPoolExecutor(max_workers=len(funcoes)) as pool:
        futuros = [pool.submit(f) for f in funcoes]
        return [f.result() for f in futuros]
