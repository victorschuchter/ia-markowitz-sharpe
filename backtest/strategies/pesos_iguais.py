"""Carteira ingênua 1/N: o mesmo peso em todas as ações do universo (DeMiguel; Garlappi; Uppal, 2009).

Serve de referência sem estimação: se o Markowitz não supera o 1/N, o erro de estimação
consome o ganho da otimização. Com o teto de PESO_MAX, só é viável com N >= 1/PESO_MAX.
"""


def estrategia(ctx):
    n = len(ctx.universo)
    return {t: 1.0 / n for t in ctx.universo} if n else {}
