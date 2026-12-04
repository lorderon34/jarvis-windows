"""Leitura da temperatura de borda pelo AMD Display Library (driver de vídeo)."""
import ctypes as c
import os
from pathlib import Path

I = c.c_int
P = c.c_void_p
Text = c.c_char * 256
Alloc = c.WINFUNCTYPE(P, I)


class Adapter(c.Structure):
    _fields_ = [("size", I), ("index", I), ("udid", Text), ("bus", I), ("device", I),
                ("function", I), ("vendor", I), ("name", Text), ("display", Text),
                ("present", I), ("exists", I), ("driver", Text), ("driver_ext", Text),
                ("pnp", Text), ("display_index", I)]


class Sensor(c.Structure):
    _fields_ = [("supported", I), ("value", I)]


class Metrics(c.Structure):
    _fields_ = [("size", I), ("sensors", Sensor * 256)]


def edge_temperature():
    lib = c.WinDLL(str(Path(os.environ["SystemRoot"]) / "System32/atiadlxx.dll"))
    create = lib.ADL2_Main_Control_Create
    create.argtypes = [Alloc, I, c.POINTER(P)]
    destroy = lib.ADL2_Main_Control_Destroy
    destroy.argtypes = [P]
    number = lib.ADL2_Adapter_NumberOfAdapters_Get
    number.argtypes = [P, c.POINTER(I)]
    info = lib.ADL2_Adapter_AdapterInfo_Get
    info.argtypes = [P, c.POINTER(Adapter), I]
    metrics = lib.ADL2_New_QueryPMLogData_Get
    metrics.argtypes = [P, I, c.POINTER(Metrics)]
    crt = c.CDLL("ucrtbase", winmode=0x800)
    malloc = crt.malloc
    malloc.argtypes, malloc.restype = [c.c_size_t], P
    alloc = Alloc(malloc)
    ctx = P()
    if create(alloc, 1, c.byref(ctx)) != 0:
        return None
    try:
        count = I()
        if number(ctx, c.byref(count)) != 0 or not 0 < count.value < 256:
            return None
        adapters = (Adapter * count.value)()
        for adapter in adapters:
            adapter.size = c.sizeof(Adapter)
        if info(ctx, adapters, c.sizeof(adapters)) != 0:
            return None
        values = []
        for adapter in adapters:
            if not adapter.present:
                continue
            record = Metrics()
            record.size = c.sizeof(record)
            if metrics(ctx, adapter.index, c.byref(record)) == 0:
                edge = record.sensors[8]  # ADL_PMLOG_TEMPERATURE_EDGE, degrees Celsius
                if edge.supported and 0 < edge.value < 150:
                    values.append(edge.value)
        return max(values, default=None)
    finally:
        destroy(ctx)
