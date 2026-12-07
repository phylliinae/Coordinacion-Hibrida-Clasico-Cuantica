"""Contrato y almacenamiento recuperados sin cambios funcionales de la v4 anterior."""

import struct
from dataclasses import dataclass


@dataclass(frozen=True)
class Escritura:
    identificador: int
    clave: int
    valor: int
    version: int

    @property
    def orden(self):
        """Orden lógico total; no representa la hora real de la escritura."""
        return self.version, self.identificador

    def codificar(self, bits_valor):
        for valor in (self.identificador, self.clave, self.version):
            if type(valor) is not int or not 0 <= valor < 2**32:
                raise ValueError("Identificador, clave y versión deben ser enteros de 32 bits")
        if type(self.valor) is not int or not 0 <= self.valor < 2**bits_valor:
            raise ValueError("Valor fuera del tamaño configurado")
        return struct.pack(
            ">III", self.identificador, self.clave, self.version
        ) + self.valor.to_bytes(bits_valor // 8, "big")

    @classmethod
    def decodificar(cls, carga, bits_valor):
        if len(carga) != 12 + bits_valor // 8:
            raise ValueError("Escritura incompleta o de tamaño incorrecto")
        identificador, clave, version = struct.unpack(">III", carga[:12])
        return cls(identificador, clave, int.from_bytes(carga[12:], "big"), version)


def crear_carga(cantidad=3, intervalo_ps=0, conflictos=False):
    """Carga idéntica para las seis combinaciones; los IDs también ordenan empates."""
    if type(cantidad) is not int or not 1 <= cantidad <= 1000:
        raise ValueError("La cantidad de escrituras debe estar entre 1 y 1000")
    if type(intervalo_ps) is not int or intervalo_ps < 0:
        raise ValueError("El intervalo debe ser un entero no negativo")
    return [
        (i * intervalo_ps, Escritura(i, 0 if conflictos else i, (7 + i) % 256, 0))
        for i in range(cantidad)
    ]


def almacenar(nodo, escritura):
    anterior = nodo.historial.get(escritura.identificador)
    if anterior is not None and anterior != escritura:
        raise ValueError("Un identificador no puede representar dos escrituras diferentes")
    if anterior is not None:
        return
    nodo.historial[escritura.identificador] = escritura
    actual = nodo.almacen.get(escritura.clave)
    if actual is None or escritura.orden > actual.orden:
        nodo.almacen[escritura.clave] = escritura
    nodo.transporte.anotar("escritura_aplicada", valor=escritura.identificador)
