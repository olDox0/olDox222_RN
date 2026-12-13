# Blitz — Integração Doxly ↔ ORN (PDJ Fase 1)

## Decisões fixadas
- Atalho: Alt+I (registrado SÓ no 100_keymap_manager.lua)
- Painel: card flutuante estilo ShelfHub, com diálogo input/output
- Seleção de texto no documento entra como contexto da conversa
- Se servidor ORN offline: toast solicita abrir (nunca bloqueia UI)

## Camadas (risco isolado)
- Camada 1: mecânica do painel + transporte MOCK (sem servidor)
- Camada 2: transporte real (contrato abaixo) — depende do ground truth F0

## Contrato de transporte (provisório — validar em F0)
GET  /v1/health  -> {"status":"ok","model":"..."}
POST /v1/think   {"prompt":str,"max_tokens":int}
                 -> {"text":str,"tokens":int,"elapsed_s":float}

## Desvio documentado do padrão
Teclas de DIGITAÇÃO do painel (return/backspace/escape) são registradas
no próprio template com comandos gateados por predicate de foco.
Motivo: registrar teclas de digitação como globais no master arrisca
o editor inteiro se o predicate falhar. Alt+I (tecla nova, sem conflito)
permanece no master, que é a autoridade.

## Pontos de atenção (teste manual obrigatório)
1. Enter continua funcionando no editor com painel FECHADO
2. Digitação no documento não vaza para o painel aberto
3. Ghost Enter Guard do HUD continua ativo (não duplicar debounce)

## Pendência F0 (bloqueia Camada 2)
orn server --help  /  orn web --help  /  findstr port engine\server.py
