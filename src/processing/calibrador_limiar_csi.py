"""
WHOFI ESP32 - SCRIPT DE CALIBRAÇÃO EMPÍRICA DE LIMIAR (CSI)
-----------------------------------------------------------------------------
Coleta estatísticas do ambiente (Sala Vazia vs. 1 Pessoa) para calcular
empiricamente os limiares exatos (VARIANCE_THRESHOLD e VARIANCE_THRESHOLD_2PLUS)
em ambientes com alto ruído de RF (computadores, vidros, reflexões multipath).
"""

import serial
import serial.tools.list_ports
import struct
import math
import numpy as np
import time
from collections import deque

BAUDRATE = 921600
DEFAULT_PORT = "COM4"

MAGIC1 = 0xAA
MAGIC2 = 0x55
HEADER_FORMAT = "<BBIbH"
HEADER_SIZE = struct.calcsize(HEADER_FORMAT)

WINDOW_SIZE = 40
FIRST_SUBCARRIER = 6
LAST_SUBCARRIER = 58

def auto_select_port():
    ports = list(serial.tools.list_ports.comports())
    if not ports:
        return DEFAULT_PORT
    for p in ports:
        if any(chip in p.description for chip in ["CP210", "CH340", "FTDI", "USB"]):
            return p.device
    return ports[0].device if ports else DEFAULT_PORT

def read_exact(ser, n_bytes):
    data = bytearray()
    while len(data) < n_bytes:
        chunk = ser.read(n_bytes - len(data))
        if not chunk:
            return None
        data.extend(chunk)
    return bytes(data)

def parse_binary_frame(ser):
    while True:
        b1 = ser.read(1)
        if not b1:
            return None
        if b1[0] == MAGIC1:
            b2 = ser.read(1)
            if b2 and b2[0] == MAGIC2:
                break

    rest_header = read_exact(ser, HEADER_SIZE - 2)
    if not rest_header:
        return None

    full_header_bytes = bytes([MAGIC1, MAGIC2]) + rest_header
    m1, m2, seq, rssi, payload_len = struct.unpack(HEADER_FORMAT, full_header_bytes)

    if payload_len == 0 or payload_len > 256:
        return None

    payload_bytes = read_exact(ser, payload_len)
    if not payload_bytes:
        return None

    checksum_byte = ser.read(1)
    if not checksum_byte:
        return None
    expected_checksum = checksum_byte[0]

    calc_checksum = (sum(full_header_bytes) + sum(payload_bytes)) & 0xFF
    if calc_checksum != expected_checksum:
        return None

    raw_iq = np.frombuffer(payload_bytes, dtype=np.int8)
    num_subcarriers = len(raw_iq) // 2
    if num_subcarriers < LAST_SUBCARRIER:
        return None

    amps = []
    for i in range(FIRST_SUBCARRIER, min(LAST_SUBCARRIER, num_subcarriers)):
        real = float(raw_iq[i * 2])
        imag = float(raw_iq[i * 2 + 1])
        amp = math.sqrt(real * real + imag * imag)
        amps.append(amp)

    return seq, rssi, num_subcarriers, np.array(amps)

def coletar_amostras_variancia(ser, duracao_segundos=20, label=""):
    print(f"\n[+] Coletando dados para '{label}' durante {duracao_segundos} segundos...")
    print("    Mantenha o ambiente no estado solicitado!")
    
    variances = []
    amplitude_window = deque(maxlen=WINDOW_SIZE)
    t_end = time.time() + duracao_segundos
    count = 0

    while time.time() < t_end:
        parsed = parse_binary_frame(ser)
        if parsed is None:
            continue
        
        seq, rssi, sub_cnt, amplitudes = parsed
        mean_amp = np.mean(amplitudes)
        amplitude_window.append(mean_amp)
        
        if len(amplitude_window) >= WINDOW_SIZE:
            var = np.var(amplitude_window)
            variances.append(var)
            count += 1
            if count % 10 == 0:
                print(f"    [Amostra {count:3d}] Variância Instantânea: {var:6.2f} | RSSI: {rssi} dBm")
                
    return np.array(variances)

def main():
    port_name = auto_select_port()
    print("==================================================================")
    print("  WHOFI ESP32 - CALIBRADOR EMPÍRICO DE LIMIARES CSI  ")
    print("==================================================================")
    print(f"[+] Conectando na porta: {port_name} a {BAUDRATE} bps...")

    try:
        ser = serial.Serial(port_name, BAUDRATE, timeout=0.5)
        ser.reset_input_buffer()
        print("[+] Conexão serial ativa!\n")
    except Exception as e:
        print(f"[X] Erro ao abrir a porta {port_name}: {e}")
        return

    input("--> PASSO 1: Deixe a sala TOTALMENTE VAZIA (com computadores ligados) e pressione ENTER para calibrar...")
    var_vazia = coletar_amostras_variancia(ser, duracao_segundos=20, label="SALA VAZIA")

    if len(var_vazia) == 0:
        print("[X] Não foram recebidos pacotes suficientes. Verifique a ESP32.")
        ser.close()
        return

    media_vazia = np.mean(var_vazia)
    std_vazia = np.std(var_vazia)
    p95_vazia = np.percentile(var_vazia, 95)
    max_vazia = np.max(var_vazia)

    print("\n------------------------------------------------------------------")
    print("📊 RESULTADOS ESTATÍSTICOS - SALA VAZIA:")
    print(f"   - Média da Variância (μ):   {media_vazia:.2f}")
    print(f"   - Desvio Padrão (σ):        {std_vazia:.2f}")
    print(f"   - Percentil 95% (P95):      {p95_vazia:.2f}")
    print(f"   - Variância Máxima (Picos): {max_vazia:.2f}")
    print("------------------------------------------------------------------")

    limiar_1_pessoa_sugerido = round(max(p95_vazia + 2.0 * std_vazia, max_vazia * 1.25), 1)
    limiar_2_pessoas_sugerido = round(limiar_1_pessoa_sugerido * 2.5, 1)

    print("\n🎯 VALORES SUGERIDOS PARA A SUA SALA (Com Vidros e Computadores):")
    print(f"   -> VARIANCE_THRESHOLD (1 Pessoa):  {limiar_1_pessoa_sugerido}")
    print(f"   -> VARIANCE_THRESHOLD_2PLUS (2+):   {limiar_2_pessoas_sugerido}")

    input("\n--> PASSO 2: Peça para 1 PESSOA andar na sala e pressione ENTER para testar o limiar...")
    var_1p = coletar_amostras_variancia(ser, duracao_segundos=15, label="1 PESSOA EM MOVIMENTO")

    if len(var_1p) > 0:
        media_1p = np.mean(var_1p)
        min_1p = np.min(var_1p)
        print("\n------------------------------------------------------------------")
        print("📊 RESULTADOS ESTATÍSTICOS - 1 PESSOA:")
        print(f"   - Média da Variância: {media_1p:.2f}")
        print(f"   - Variância Mínima:   {min_1p:.2f}")
        print("------------------------------------------------------------------")
        
        if min_1p > limiar_1_pessoa_sugerido:
            print("✅ CALIBRAÇÃO PERFEITA! O limiar separa 100% dos casos de Sala Vazia vs. 1 Pessoa.")
        else:
            print("⚠️ ATENÇÃO: O limiar sugerido está muito próximo do movimento mínimo. Ajuste fino recomendado.")

    print("\n==================================================================")
    print("📝 COPIE E COLE ESSAS LINHAS NO SEU 'leitor_csi_binario_v3.py':")
    print(f"VARIANCE_THRESHOLD = {limiar_1_pessoa_sugerido}")
    print(f"VARIANCE_THRESHOLD_2PLUS = {limiar_2_pessoas_sugerido}")
    print("==================================================================")

    ser.close()

if __name__ == "__main__":
    main()
