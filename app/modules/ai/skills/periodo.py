"""Resolução de período para as skills de análise.

Toda skill que olha para o passado aceita os mesmos três parâmetros: um atalho
(`periodo`) ou um intervalo explícito (`data_inicio`/`data_fim`). Isso evita que
cada skill invente o seu próprio jeito de recortar o tempo — e evita o caso pior,
em que a skill ignora o período e responde com o histórico inteiro sem avisar.
"""
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

ATALHOS = [
    "hoje",
    "ontem",
    "ultimos_7_dias",
    "ultimos_30_dias",
    "ultimos_90_dias",
    "mes_atual",
    "mes_passado",
    "ano_atual",
    "tudo",
]

PADRAO = "ultimos_30_dias"


@dataclass(frozen=True)
class Periodo:
    inicio: date | None
    fim: date | None
    rotulo: str

    @property
    def dias(self) -> int:
        """Tamanho do período em dias (1 quando é um único dia)."""
        if self.inicio is None or self.fim is None:
            return 0
        return (self.fim - self.inicio).days + 1

    def anterior(self) -> "Periodo":
        """Período imediatamente anterior, do mesmo tamanho — base da comparação."""
        if self.inicio is None or self.fim is None:
            return Periodo(None, None, "sem período anterior")
        fim = self.inicio - timedelta(days=1)
        inicio = fim - timedelta(days=self.dias - 1)
        return Periodo(inicio, fim, f"{inicio.strftime('%d/%m/%Y')} a {fim.strftime('%d/%m/%Y')}")

    def filtros(self, coluna) -> list:
        """Condições SQL para uma coluna de data ou data/hora."""
        if self.inicio is None or self.fim is None:
            return []
        return [
            coluna >= datetime.combine(self.inicio, time.min),
            coluna <= datetime.combine(self.fim, time.max),
        ]


def _rotulo(inicio: date, fim: date) -> str:
    if inicio == fim:
        return inicio.strftime("%d/%m/%Y")
    return f"{inicio.strftime('%d/%m/%Y')} a {fim.strftime('%d/%m/%Y')}"


def resolver_periodo(
    periodo: str | None = None,
    data_inicio: str | None = None,
    data_fim: str | None = None,
    padrao: str = PADRAO,
) -> Periodo:
    """Converte o que o modelo enviou em um intervalo de datas concreto.

    Levanta ValueError com mensagem em português quando a entrada é inválida —
    as skills devolvem isso ao modelo, que explica ao usuário.
    """
    hoje = date.today()

    # Intervalo explícito tem precedência sobre o atalho
    if data_inicio or data_fim:
        try:
            inicio = date.fromisoformat(data_inicio) if data_inicio else hoje
            fim = date.fromisoformat(data_fim) if data_fim else hoje
        except ValueError:
            raise ValueError("Datas devem estar no formato AAAA-MM-DD (ex: 2026-08-01).") from None
        if inicio > fim:
            raise ValueError("A data inicial não pode ser posterior à data final.")
        return Periodo(inicio, fim, _rotulo(inicio, fim))

    escolhido = (periodo or padrao).strip().lower()

    if escolhido == "tudo":
        return Periodo(None, None, "todo o histórico")
    if escolhido == "hoje":
        return Periodo(hoje, hoje, _rotulo(hoje, hoje))
    if escolhido == "ontem":
        ontem = hoje - timedelta(days=1)
        return Periodo(ontem, ontem, _rotulo(ontem, ontem))
    if escolhido in ("ultimos_7_dias", "ultimos_30_dias", "ultimos_90_dias"):
        dias = int(escolhido.split("_")[1])
        inicio = hoje - timedelta(days=dias - 1)
        return Periodo(inicio, hoje, f"últimos {dias} dias ({_rotulo(inicio, hoje)})")
    if escolhido == "mes_atual":
        inicio = hoje.replace(day=1)
        return Periodo(inicio, hoje, f"mês atual ({_rotulo(inicio, hoje)})")
    if escolhido == "mes_passado":
        fim = hoje.replace(day=1) - timedelta(days=1)
        inicio = fim.replace(day=1)
        return Periodo(inicio, fim, f"mês passado ({_rotulo(inicio, fim)})")
    if escolhido == "ano_atual":
        inicio = hoje.replace(month=1, day=1)
        return Periodo(inicio, hoje, f"ano atual ({_rotulo(inicio, hoje)})")

    raise ValueError(
        f"Período '{periodo}' não reconhecido. Use um de: {', '.join(ATALHOS)}, "
        "ou informe data_inicio e data_fim no formato AAAA-MM-DD."
    )


def parametros_periodo(descricao_extra: str = "") -> dict:
    """Bloco de parâmetros de período, para reaproveitar no schema das skills."""
    return {
        "periodo": {
            "type": "string",
            "enum": ATALHOS,
            "description": (
                f"Atalho de período (padrão: {PADRAO}). {descricao_extra}".strip()
            ),
        },
        "data_inicio": {
            "type": "string",
            "description": "Início do intervalo no formato AAAA-MM-DD. Tem precedência sobre 'periodo'.",
        },
        "data_fim": {
            "type": "string",
            "description": "Fim do intervalo no formato AAAA-MM-DD.",
        },
    }


def variacao(atual: float, anterior: float) -> dict:
    """Variação entre dois valores, já pronta para a IA citar.

    Um número sozinho não é análise: o que informa é a comparação.
    """
    if anterior == 0:
        return {
            "valor_anterior": 0.0,
            "variacao_percentual": None,
            "resumo": "sem base de comparação no período anterior",
        }
    pct = (atual - anterior) / abs(anterior) * 100
    direcao = "alta" if pct > 0 else "queda" if pct < 0 else "estável"
    return {
        "valor_anterior": round(anterior, 2),
        "variacao_percentual": round(pct, 2),
        "resumo": f"{direcao} de {abs(pct):.1f}% em relação ao período anterior",
    }
