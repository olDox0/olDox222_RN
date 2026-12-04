# -*- coding: utf-8 -*-
# engine/telemetry/forensic.py
"""
Forensic log — imprime traceback completo em falhas de produção.

Antes: só mostrava file:line do frame atual.
Agora: mostra a stack inteira + tipo + mensagem + (opcional) locals.

God: Hórus (observabilidade) + Anúbis (auditoria).
OSL-15: nunca levanta exceção; se falhar, só não imprime.
OSL-12: telemetria não altera comportamento (só leitura).
"""

from __future__ import annotations

import os
import sys
import traceback


def emit_forensic_log(
    exc: Exception,
    func_name: str = "Unknown",
    *,
    full: bool = True,
    show_locals: bool = False,
) -> None:
    """
    Imprime log forense com traceback completo.

    Args:
        exc: exceção capturada.
        func_name: nome da função/módulo onde foi capturada (pra contexto).
        full: se True, imprime a stack completa.
        show_locals: se True, mostra variáveis locais de cada frame
                     (útil pra debug, ruidoso em produção).
    """
    try:
        _, _, exc_tb = sys.exc_info()

        # cabeçalho com o frame onde foi capturado
        if exc_tb is not None:
            f_name = os.path.split(exc_tb.tb_frame.f_code.co_filename)[1]
            line_n = exc_tb.tb_lineno
        else:
            f_name = "Unknown"
            line_n = 0

        print(
            f"\033[1;34m[ FORENSIC ]\033[0m "
            f"\033[1mFile: {f_name} | L: {line_n} | Func: {func_name}\033[0m",
            file=sys.stderr,
        )
        print(
            f"\033[31m  ■ Type: {type(exc).__name__} | "
            f"Value: {exc}\033[0m",
            file=sys.stderr,
        )

        if full and exc_tb is not None:
            print(
                "\033[1;33m  ■ Traceback:\033[0m",
                file=sys.stderr,
            )
            # traceback.format_exception retorna lista de linhas
            # (Type, Value, Traceback completo)
            tb_lines = traceback.format_exception(
                type(exc), exc, exc_tb,
            )
            for line in tb_lines:
                # indentar pra ficar legível
                for subline in line.rstrip().splitlines():
                    print(
                        f"\033[2m    {subline}\033[0m",
                        file=sys.stderr,
                    )

            if show_locals:
                print(
                    "\033[1;33m  ■ Locals:\033[0m",
                    file=sys.stderr,
                )
                tb = exc_tb
                while tb is not None:
                    frame = tb.tb_frame
                    locals_dict = frame.f_locals
                    if locals_dict:
                        print(
                            f"\033[2m    -- {frame.f_code.co_name} "
                            f"({tb.tb_lineno})\033[0m",
                            file=sys.stderr,
                        )
                        for k, v in list(locals_dict.items())[:10]:
                            try:
                                repr_v = repr(v)[:80]
                            except Exception:
                                repr_v = "<unrepr>"
                            print(
                                f"\033[2m       {k} = {repr_v}\033[0m",
                                file=sys.stderr,
                            )
                    tb = tb.tb_next
    except Exception:
        # OSL-15: forensic nunca falha; se falhar, só não imprime
        pass
