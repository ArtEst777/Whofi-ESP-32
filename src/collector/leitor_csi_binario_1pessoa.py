"""
WHOFI ESP32 - DETECTOR DE 1 PESSOA VIA VARIÂNCIA CSI
-----------------------------------------------------------------------------
Código calibrado com dados empíricos de bancada de laboratório:
  - Sala Vazia: Média μ = 1.47 | P95 = 2.70 | Pico Máximo = 6.70
  - Limiar Calibrado (1 Pessoa): VARIANCE_THRESHOLD = 8.4

Este script decodifica o protocolo binário da ESP32 (921.600 bps), filtra as
subportadoras úteis (6 a 58), calcula a variância em janela deslizante de 40 amostras
e exibe em tempo real se a sala está VAZIA ou com 1 PESSOA DETECTADA.
"""

import serial
import serial.tools.list_ports
import struct
import math
import numpy as np
import time
import csv
from collections import deque
import matplotlib.pyplot as plt

# ==============================================================================
# CONFIGURAÇÕES DO PROTOCOLO E DA SERIAL
# ==============================================================================
BAUDRATE = 921600               # Velocidade da UART da ESP32
DEFAULT_PORT = "COM4"           # Porta padrão no Windows ("COM4" ou "/dev/ttyUSB0" no Linux)

MAGIC1 = 0xAA
MAGIC2 = 0x55
HEADER_FORMAT = "<BBIbH"        # magic1(1B), magic2(1B), seq(4B), rssi(1B), payload_len(2B)
HEADER_SIZE = struct.calcsize(HEADER_FORMAT) # 9 bytes

WINDOW_SIZE = 40                # Janela móvel de amostragem (~0.8s a 1.0s)

# ==============================================================================
# LIMIAR EMPÍRICO CALIBRADO PARA BANCADA DE LABORATÓRIO (SALA COM PCs E VIDROS)
# Dados de referência: Pico Máx Vazia = 6.70 | Limiar Seguro = 8.40
# ==============================================================================
VARIANCE_THRESHOLD = 8.4        # < 8.4 = SALA VAZIA | >= 8.4 = 1 PESSOA DETECTADA

FIRST_SUBCARRIER = 6            # Subportadoras válidas de dados OFDM
LAST_SUBCARRIER = 58

PLOT_HISTORY_LEN = 100          # Amostras visíveis na tela (~2 a 3 segundos de histórico)
UPDATE_PLOT_EVERY = 3           # Atualização gráfica a cada 3 pacotes (alta performance)

# Buffers de dados
amplitude_window = deque(maxlen=WINDOW_SIZE)
history_timestamps = deque(maxlen=PLOT_HISTORY_LEN)
history_variances = deque(maxlen=PLOT_HISTORY_LEN)
history_rssi = deque(maxlen=PLOT_HISTORY_LEN)
history_amplitudes = deque(maxlen=PLOT_HISTORY_LEN)

def auto_select_port():
    """Detecta automaticamente a porta serial da ESP32."""
    ports = list(serial.tools.list_ports.comports())
    if not ports:
        return DEFAULT_PORT
    for p in ports:
        if any(chip in p.description for chip in ["CP210", "CH340", "FTDI", "USB"]):
            return p.device
    return ports[0].device if ports else DEFAULT_PORT

def read_exact(ser, n_bytes):
    """Lê exatamente n_bytes do buffer serial com tratamento de timeout."""
    data = bytearray()
    while len(data) < n_bytes:
        chunk = ser.read(n_bytes - len(data))
        if not chunk:
            return None
        data.extend(chunk)
    return bytes(data)

def parse_binary_frame(ser):
    """
    Sincroniza e decodifica o pacote binário v2 da ESP32:
    [0xAA][0x55][SEQ:4B][RSSI:1B][PAYLOAD_LEN:2B][PAYLOAD...][CHECKSUM:1B]
    """
    # 1. Busca sincronismo 0xAA 0x55
    while True:
        b1 = ser.read(1)
        if not b1:
            return None
        if b1[0] == MAGIC1:
            b2 = ser.read(1)
            if b2 and b2[0] == MAGIC2:
                break

    # 2. Cabeçalho de 9 bytes
    rest_header = read_exact(ser, HEADER_SIZE - 2)
    if not rest_header:
        return None

    full_header_bytes = bytes([MAGIC1, MAGIC2]) + rest_header
    m1, m2, seq, rssi, payload_len = struct.unpack(HEADER_FORMAT, full_header_bytes)

    if payload_len == 0 or payload_len > 256:
        return None

    # 3. Payload I/Q
    payload_bytes = read_exact(ser, payload_len)
    if not payload_bytes:
        return None

    # 4. Checksum
    checksum_byte = ser.read(1)
    if not checksum_byte:
        return None
    expected_checksum = checksum_byte[0]

    # Validação do Checksum
    calc_checksum = (sum(full_header_bytes) + sum(payload_bytes)) & 0xFF
    if calc_checksum != expected_checksum:
        return None

    # Converte subportadoras I/Q
    raw_iq = np.frombuffer(payload_bytes, dtype=np.int8)
    num_subcarriers = len(raw_iq) // 2
    if num_subcarriers < LAST_SUBCARRIER:
        return None

    amps = []
    for i in range(FIRST_SUBCARRIER, min(LAST_SUBCARRIER, num_subcarriers)):
        real = float(raw_iq[i * 2])
        imag = float(raw_iq[i * 2 + 1])
        amps.append(math.sqrt(real * real + imag * imag))

    return seq, rssi, num_subcarriers, np.array(amps)

def main():
    port_name = auto_select_port()
    print("==================================================================")
    print("      WHOFI ESP32 - DETECTOR DE 1 PESSOA (BANCADA LABORATÓRIO)    ")
    print("==================================================================")
    print(f"[+] Conectando à ESP32 na porta {port_name} ({BAUDRATE} bps)...")
    print(f"[+] Limiar de Calibração: VARIANCE_THRESHOLD = {VARIANCE_THRESHOLD:.1f}")

    try:
        ser = serial.Serial(port_name, BAUDRATE, timeout=0.5)
        ser.reset_input_buffer()
        print("[+] Conexão serial ativa! Aguardando amostragem de CSI...\n")
    except Exception as e:
        print(f"[X] Erro ao abrir a porta {port_name}: {e}")
        print("    Verifique se o Monitor Serial da Arduino IDE está FECHADO.")
        return

    csv_filename = f"dataset_csi_1pessoa_{int(time.time())}.csv"
    print(f"[+] Gravando dados da amostragem em: {csv_filename}\n")

    plt.ion()
    fig, (ax_var, ax_rssi) = plt.subplots(2, 1, figsize=(10, 7), sharex=True)
    fig.canvas.manager.set_window_title("Whofi ESP32 - Detecção de 1 Pessoa (CSI)")

    # Subplot 1: Variância Temporal & Limiar de 1 Pessoa (8.4)
    line_var, = ax_var.plot([], [], color='#0072b2', linewidth=2, label='Variância Temporal (σ²)')
    line_thresh = ax_var.axhline(y=VARIANCE_THRESHOLD, color='#d55e00', linestyle='--', linewidth=2, 
                                 label=f'Limiar Calibrado 1 Pessoa ({VARIANCE_THRESHOLD:.1f})')
    
    status_text = ax_var.text(0.02, 0.85, 'Aguardando pacotes...', transform=ax_var.transAxes,
                              fontsize=13, fontweight='bold', 
                              bbox=dict(boxstyle='round,pad=0.5', facecolor='white', alpha=0.9, edgecolor='#ccc'))

    ax_var.set_ylabel('Variância (σ²)', fontsize=11, fontweight='bold')
    ax_var.set_title('Sensoriamento Wi-Fi CSI - Detector de Presença (1 Pessoa)', fontsize=13, fontweight='bold', pad=10)
    ax_var.grid(True, linestyle=':', alpha=0.6)
    ax_var.legend(loc='upper right', frameon=True)

    # Subplot 2: RSSI e Amplitude Média
    line_rssi, = ax_rssi.plot([], [], color='#009e73', linewidth=1.5, label='RSSI (dBm)')
    ax_rssi_amp = ax_rssi.twinx()
    line_amp, = ax_rssi_amp.plot([], [], color='#cc79a7', linestyle=':', linewidth=1.5, label='Amplitude Média (|H|)')

    ax_rssi.set_xlabel('Amostras de CSI (Tempo Real)', fontsize=11, fontweight='bold')
    ax_rssi.set_ylabel('RSSI (dBm)', fontsize=10, color='#009e73', fontweight='bold')
    ax_rssi_amp.set_ylabel('Amplitude (|H|)', fontsize=10, color='#cc79a7', fontweight='bold')
    ax_rssi.grid(True, linestyle=':', alpha=0.6)

    lines = [line_rssi, line_amp]
    labels = [l.get_label() for l in lines]
    ax_rssi.legend(lines, labels, loc='upper right', frameon=True)

    plt.tight_layout()

    packet_counter = 0
    t0 = time.time()

    with open(csv_filename, 'w', newline='') as f_csv:
        writer = csv.writer(f_csv)
        writer.writerow(["Timestamp_s", "Seq", "RSSI", "NumSubcarriers", "MeanAmplitude", "Variance", "Status"])

        try:
            while plt.fignum_exists(fig.number):
                parsed = parse_binary_frame(ser)
                if parsed is None:
                    continue

                seq, rssi, subcarriers_cnt, amplitudes = parsed
                mean_amp = np.mean(amplitudes)
                amplitude_window.append(mean_amp)
                packet_counter += 1

                if len(amplitude_window) >= 10:
                    variance = np.var(amplitude_window)
                    is_detected = (variance >= VARIANCE_THRESHOLD)
                    status_str = "1_PESSOA_DETECTADA" if is_detected else "SALA_VAZIA"

                    # Registra no arquivo CSV
                    writer.writerow([round(time.time() - t0, 3), seq, rssi, subcarriers_cnt, round(mean_amp, 2), round(variance, 2), status_str])

                    history_timestamps.append(packet_counter)
                    history_variances.append(variance)
                    history_rssi.append(rssi)
                    history_amplitudes.append(mean_amp)

                    # Atualiza a interface gráfica
                    if packet_counter % UPDATE_PLOT_EVERY == 0 and len(history_timestamps) > 2:
                        x_data = list(history_timestamps)

                        line_var.set_data(x_data, list(history_variances))
                        line_rssi.set_data(x_data, list(history_rssi))
                        line_amp.set_data(x_data, list(history_amplitudes))

                        ax_var.set_xlim(x_data[0], x_data[-1])
                        ax_var.set_ylim(0, max(max(history_variances) * 1.25, VARIANCE_THRESHOLD + 5.0))

                        ax_rssi.set_xlim(x_data[0], x_data[-1])
                        ax_rssi.set_ylim(min(history_rssi) - 5, max(history_rssi) + 5)
                        ax_rssi_amp.set_ylim(min(history_amplitudes) * 0.8, max(history_amplitudes) * 1.2)

                        # Atualiza o indicador visual de estado (1 Pessoa vs Vazia)
                        if is_detected:
                            status_text.set_text(f"🔴 1 PESSOA DETECTADA NA SALA | σ²: {variance:.2f}")
                            status_text.set_color('#d55e00')
                            status_text.set_bbox(dict(boxstyle='round,pad=0.5', facecolor='#ffe6e6', alpha=0.95, edgecolor='#d55e00'))
                        else:
                            status_text.set_text(f"🟢 SALA VAZIA (Sem Movimento) | σ²: {variance:.2f}")
                            status_text.set_color('#009e73')
                            status_text.set_bbox(dict(boxstyle='round,pad=0.5', facecolor='#e6fff2', alpha=0.95, edgecolor='#009e73'))

                        fig.canvas.draw_idle()
                        fig.canvas.start_event_loop(0.001)

                    if packet_counter % 10 == 0:
                        disp_status = "🔴 1 PESSOA DETECTADA" if is_detected else "🟢 SALA VAZIA"
                        print(f"Frame #{seq:6d} | RSSI: {rssi:3d} dBm | Variância: {variance:6.2f} | Status: {disp_status}")

        except KeyboardInterrupt:
            print("\n\n[+] Leitura e estatização encerradas pelo usuário.")
        finally:
            plt.ioff()
            plt.close('all')
            if ser.is_open:
                ser.close()
                print("[+] Porta serial liberada com segurança.")

if __name__ == "__main__":
    main()
