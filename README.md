<h1 align="center">Whofi ESP32 — Sensoriamento Wi-Fi CSI & Visão Computacional</h1>

<p align="center">
  <strong>Sistema Multimodal de Estimativa de Presença e Ocupação Espacial</strong>
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Padr%C3%A3o-IEEE%20802.11bf--2025-0A66C2?style=flat-square" alt="IEEE 802.11bf-2025" />
  <img src="https://img.shields.io/badge/Firmware-ESP32%20(Arduino%20IDE%20%2F%20ESP--IDF)-E7352C?style=flat-square" alt="ESP32 Arduino IDE / ESP-IDF" />
  <img src="https://img.shields.io/badge/Amostragem-20%E2%80%9350%20Hz%20(64%20Subp.)-2EA44F?style=flat-square" alt="20-50 Hz / 64 Subportadoras" />
  <img src="https://img.shields.io/badge/Privacidade-Privacy%20by%20Design%20(LGPD)-6F42C1?style=flat-square" alt="Privacy by Design" />
  <a href="LICENSE"><img src="https://img.shields.io/badge/Licen%C3%A7a-MIT-blue?style=flat-square" alt="Licença MIT" /></a>
</p>

---

## 1. Visão Geral

O **Whofi ESP32** é uma plataforma aberta e modular de pesquisa e engenharia para estimar presença, ocupação e deslocamento de pessoas em ambientes internos de forma **passiva e *device-free***, sem exigir que os usuários portem smartphones ou estejam conectados à rede Wi-Fi.

Os experimentos iniciais estão sendo conduzidos em **bancada de laboratório** — aproveitando a estabilidade e a qualidade de roteadores dedicados (como o TP-Link Archer GX90 / AX11000) — com arquitetura pensada para ser replicável e aplicável em qualquer ambiente interno.

A plataforma combina duas modalidades complementares:
1. **Sensoriamento por Radiofrequência (Wi-Fi CSI):** Análise de alterações de amplitude e fase nas subportadoras OFDM (*Channel State Information*) causadas pela interação do corpo humano com o canal sem fio.
2. **Visão Computacional (*Ground Truth* Opcional):** Uso de webcams ou câmeras IP para calibração óptica de contagem (em baixa resolução / *Sub Stream*) e validação experimental da rotulagem dos sinais de RF.

### Aplicações e Objetivos
- **Gestão e ocupação de espaços:** Identificar ambientes ociosos, subutilizados ou com alta lotação em tempo real.
- **Eficiência energética e infraestrutura:** Acionar ou otimizar climatização, iluminação e rotinas operacionais com base no uso real.
- **Análise espaço-temporal:** Gerar séries temporais, métricas de fluxo e mapas de ocupação por zona.
- **Fusão RF-Visual:** Superar pontos cegos ópticos por meio de RF e compensar interferências físicas de RF com referência visual.

---

## 2. Estrutura do Repositório

```text
.
├── datasets/
│   └── lab_poc/                               # Datasets rotulados de bancada e piloto (0 a 5+ pessoas)
├── docs/
│   ├── architecture/                          # Especificação técnica e relatórios de arquitetura/viabilidade
│   │   ├── documento_descricao_projeto_whofi.pdf
│   │   └── Relatório Técnico - Arquitetura e Viabilidade de Hardware para Sensoriamento WhoFi.pdf
│   ├── hardware/                              # Requisitos de rede e manuais do roteador de bancada
│   │   ├── guia_requisitos_rede_csi.pdf
│   │   └── archer-gx90/                       # Datasheets e guias do TP-Link Archer GX90 / AX
│   └── references/
│       └── referencias_whofi.bib              # Base bibliográfica em BibTeX
├── firmware/
│   └── arduino IDE/
│       └── codigo_csi_binario_uart_v2/
│           └── codigo_csi_binario_uart_v2.ino # Firmware ESP32 (Arduino IDE) — streaming binário UART 921600 bps
├── src/
│   ├── collector/                             # Scripts de ingestão serial/rede (UART 921600 bps -> CSV)
│   │   └── leitor_csi_binario_1pessoa.py      # Coletor serial binário + detector em tempo real (1 pessoa)
│   ├── processing/                            # Calibração estatística e filtros digitais (Hampel, DWT, z-score)
│   │   └── calibrador_limiar_csi.py           # Calibrador empírico de limiares de variância CSI
│   └── models/                                # Modelos de ML/DL (LogitBoost, CNN + BiLSTM + Attention, YOLO)
├── .gitignore
├── LICENSE
└── README.md
```

---

## 3. Arquitetura de Hardware e Topologia

O projeto parte de uma **bancada experimental de laboratório** (para validação rápida de RF e calibração) e escala de forma modular para **ambientes multi-zona e prediais**:

### 3.1. Bancada Experimental (Laboratório) — Arquitetura Desacoplada TX/RX
Conforme a análise técnica em [`Relatório Técnico`](docs/architecture/Relat%C3%B3rio%20T%C3%A9cnico%20-%20Arquitetura%20e%20Viabilidade%20de%20Hardware%20para%20Sensoriamento%20WhoFi.pdf), a topologia de bancada utiliza:

| Componente | Papel | Hardware / Configuração | Métrica / Saída |
| :--- | :--- | :--- | :--- |
| **Transmissor (TX)** | Iluminador RF estável | **TP-Link Archer AX11000 / GX90** (banda dedicada) ou **ESP32** | Quadros UDP / ICMP / ESP-NOW (20–50 Hz) |
| **Receptor (RX) — PoC** | Captura de camada física (PoC) | **ESP32 / ESP32-S3** (`firmware/arduino IDE/` / [espressif/esp-csi](https://github.com/espressif/esp-csi)) | Vetor bruto I/Q via UART binária (`921600 bps`) |
| **Receptor (RX) — Multi-Zona** | Captura Wi-Fi 6 em múltiplas zonas | Estações Linux (Ubuntu + **PicoScenes**) com placas **Intel AX200/AX210** | Matrizes CSI em 5 GHz (802.11ax) |
| **Servidor de Registro** | Ingestão e fusão | Script Python (`src/collector/` e `src/processing/`) | Séries temporais e CSVs rotulados |
| **Câmeras / Webcams** | Validação (*Ground Truth*) | Webcams USB ou Câmeras IP (ONVIF/RTSP) | Contagem de referência / ROI |

> **Observação sobre roteadores Broadcom (ex.: Archer AX11000/GX90):** Firmwares proprietários Broadcom não expõem CSI bruto nem suportam OpenWrt/Nexmon; por isso, o roteador atua exclusivamente como **transmissor (TX)** estável na arquitetura desacoplada, aproveitando sua qualidade de rádio e múltiplas bandas.

### 3.2. Estratégia de Escalonamento Multi-Zona
A arquitetura permite expandir de uma bancada simples para múltiplos cômodos em etapas graduais:
1. **Célula Mínima (Bancada):** 1 transmissor estável (roteador ou ESP32) + 1 nó receptor ESP32 enviando CSI por UART.
2. **Calibração Empírica do Ambiente:** Medição de linha de base (sala vazia vs. presença) para compensar reflexões *multipath* de vidros, mesas e equipamentos.
3. **Divisão Espacial Multi-Zona:** Múltiplos receptores dedicados por zona (ESP32 ou Intel AX200/AX210 + PicoScenes) integrados a câmeras como *ground truth* para calibrar fronteiras (*handover*).
4. **Integração RF-Visual em Escala:** Uso de *Sub Stream* em baixa resolução (ex.: D1 a 1–2 FPS) com detecção anônima para economizar banda e VRAM, reservando análise de alta resolução apenas quando necessário.

---

## 4. Requisitos Críticos de Rede e RF (Checklist de Bancada)

Conforme o [`Guia Técnico de Requisitos de Rede Wi-Fi CSI`](docs/hardware/guia_requisitos_rede_csi.pdf), **qualquer variação dinâmica de canal, potência ou banda introduz ruído superior ao sinal humano**. Antes de iniciar coletas:

| Parâmetro | Configuração Exigida | Justificativa |
| :--- | :--- | :--- |
| **Frequência & Canal** | Canal Fixo (ex.: Ch. 6 em 2,4 GHz ou Ch. 36 em 5 GHz) | Evita *Auto-Channel Selection / DFS*, que corrompe a série temporal |
| **Largura de Banda** | `20 MHz` Fixo (HT20) para ESP32 (ou fixo `80 MHz` no AX11000/AX210) | Garante mapeamento estável de subportadoras OFDM (64 subp. / 56 não-nulas HT-LTF) |
| **Potência TX** | Fixa / Máxima sem variação dinâmica | Ajustes automáticos de ganho simulam falsa presença |
| **Guarda de Intervalo** | *Long GI* (`800 ns`) | Estabiliza a extração do vetor complexo $H(f)$ |
| **Smart Connect & Band Steering** | **DESABILITADO** | Impede migração automática de clientes entre 2,4 GHz e 5 GHz |
| **OFDMA / Beamforming Dinâmico** | **DESABILITADO** (Modo Estático) | Evita alterações artificiais de fase e alocação dinâmica de sub-blocos |
| **SSID & DHCP** | SSID dedicado (ex.: `WHOFI_LAB_CSI`) + Reserva DHCP por MAC | Isola o tráfego experimental e mantém IP fixo |
| **ICMP / Rate Limit** | Proteção contra *ICMP Flood* **DESABILITADA** para o nó RX | Permite disparo contínuo de pacotes a `20–50 Hz` |
| **Serial UART (ESP32)** | `921.600 bps` | Garante vazão suficiente para streaming binário das matrizes CSI ao PC |

### Checklist Rápido de Validação
1. Conexão no SSID dedicado confirmada com IP estático via DHCP.
2. Driver Wi-Fi da ESP32 inicializado em modo Promíscuo/CSI.
3. Fluxo contínuo de pacotes (UDP/ICMP) em taxa estável sem perda excessiva.
4. Matriz CSI extraída com subportadoras HT-LTF válidas (amplitude e fase).
5. **Baseline (sala vazia):** Variância temporal baixa e estável.
6. **Presença humana:** Picos nítidos de variância ao haver movimentação entre TX e RX.

---

## 5. Pipeline de Processamento de Sinal e IA

### 5.1. Módulo Wi-Fi CSI (`firmware/`, `src/collector/`, `src/processing/`, `src/models/`)
1. **Aquisição Binária na ESP32:** O firmware em [`codigo_csi_binario_uart_v2.ino`](firmware/arduino%20IDE/codigo_csi_binario_uart_v2/codigo_csi_binario_uart_v2.ino) gera tráfego UDP contínuo (~33 Hz) para o gateway e transmite os vetores I/Q via protocolo binário compacto (`[0xAA][0x55][SEQ][RSSI][LEN][PAYLOAD][CHECKSUM]`) a `921600 bps`.
2. **Calibração Empírica:** [`calibrador_limiar_csi.py`](src/processing/calibrador_limiar_csi.py) mede a variância em janela deslizante com a sala vazia vs. 1 pessoa para calcular limiares ajustados ao ruído RF de cada ambiente.
3. **Ingestão e Detecção em Tempo Real:** [`leitor_csi_binario_1pessoa.py`](src/collector/leitor_csi_binario_1pessoa.py) decodifica os quadros binários, filtra as subportadoras úteis (`6` a `58`), exibe gráficos em tempo real e grava séries em CSV.
4. **Evolução de Filtragem & ML/DL (`src/processing/` e `src/models/`):** Remoção de *outliers* via **filtro Hampel**, decomposição **DWT Wavelet (Symlet-10)**, normalização **z-score** e modelos de contagem/classificação (**LogitBoost**, **CNN + BiLSTM + Attention**).

### 5.2. Módulo de Visão Computacional (Opcional)
- **Contagem Anônima (*Sub Stream*):** Processamento em baixa resolução (1–2 FPS) com **YOLO** + rastreamento temporário (*Track ID*) e descarte imediato dos quadros em memória volátil para servir de *ground truth* ao treinamento do modelo de RF.

---

## 6. Guia Rápido de Execução (PoC com ESP32)

### Opção A — Fluxo PoC via Arduino IDE (Protocolo Binário UART)
1. Instale as dependências Python necessárias (`pyserial`, `numpy`, `matplotlib`).
2. Abra [`firmware/arduino IDE/codigo_csi_binario_uart_v2/codigo_csi_binario_uart_v2.ino`](firmware/arduino%20IDE/codigo_csi_binario_uart_v2/codigo_csi_binario_uart_v2.ino) na Arduino IDE, configure `ssid` e `password` da sua rede de teste e grave na ESP32.
3. Calibre empiricamente os limiares de variância do seu ambiente:
   ```bash
   python src/processing/calibrador_limiar_csi.py
   ```
4. Atualize `VARIANCE_THRESHOLD` em `src/collector/leitor_csi_binario_1pessoa.py` (se necessário) e execute o detector e coletor CSV em tempo real:
   ```bash
   python src/collector/leitor_csi_binario_1pessoa.py
   ```

### Opção B — Referência Oficial Espressif (ESP-IDF / `esp-csi`)
Para projetos baseados diretamente em **ESP-IDF (v5.x)**, utilize o SDK oficial disponibilizado pela fabricante da ESP32:
- **Repositório oficial:** https://github.com/espressif/esp-csi
- **Documentação oficial ESP-WIFI-CSI (ESP-IDF):** https://docs.espressif.com/projects/esp-idf/en/latest/esp32/api-guides/wifi.html#wi-fi-channel-state-information

```bash
# Exemplo usando o SDK oficial da Espressif
git clone https://github.com/espressif/esp-csi.git
cd esp-csi/examples/get-started/csi_recv_router
idf.py menuconfig
idf.py build flash monitor
```

---

## 7. Privacidade, Ética e Conformidade (LGPD)

O projeto adota **Privacy by Design** como princípio arquitetural:
1. **Ocupação agregada anônima (Wi-Fi CSI):** O sensoriamento por variação de canal RF não identifica indivíduos nem depende de dispositivos pessoais conectados.
2. **Calibração óptica não persistente:** Quando câmeras forem usadas como *ground truth* de contagem, o processamento deve ocorrer em memória volátil com descarte imediato das imagens.
3. **Dados biométricos:** Qualquer uso eventual de reconhecimento facial em projetos derivados configura dado pessoal sensível pela LGPD/ANPD e exige base legal adequada, consentimento/avaliação ética aplicável e sinalização ostensiva.

---

## 8. Documentação e Referências

- **Documentação de arquitetura e viabilidade:** [`docs/architecture/`](docs/architecture/)
- **Requisitos de rede e manuais do roteador:** [`docs/hardware/`](docs/hardware/)
- **SDK e documentação oficial ESP-CSI (Espressif):** [Repositório oficial `espressif/esp-csi`](https://github.com/espressif/esp-csi) · [Guia ESP-WIFI-CSI (ESP-IDF)](https://docs.espressif.com/projects/esp-idf/en/latest/esp32/api-guides/wifi.html#wi-fi-channel-state-information) · [Documentação teórica (`docs/en`)](https://github.com/espressif/esp-csi/tree/master/docs/en)
- **Referências bibliográficas (BibTeX):** [`docs/references/referencias_whofi.bib`](docs/references/referencias_whofi.bib)

---

## 9. Licença

Este projeto é distribuído sob a **Licença MIT**. Consulte o arquivo [`LICENSE`](LICENSE) para mais informações.
