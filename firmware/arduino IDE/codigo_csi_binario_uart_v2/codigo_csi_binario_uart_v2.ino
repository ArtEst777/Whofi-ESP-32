/*
 * ==============================================================================
 * WHOFI ESP32 - FIRMWARE BINÁRIO UART DE SENSORIAMENTO CSI (ESP32) - V2 (FIXED STACK)
 * ==============================================================================
 * Hardware: ESP32 DevKit (Receptor) + Roteador TP-Link Archer GX90 (Transmissor)
 * Plataforma: Arduino IDE (C++)
 * Correção: Aumento de memória de stack do FreeRTOS (4096 B) para prevenir reinicialização (Stack Canary).
 */

#include <WiFi.h>
#include <WiFiUdp.h>
#include "esp_wifi.h"

// ===================== CREDENCIAIS E CONFIGURAÇÕES DE REDE =====================
const char* ssid     = "SUA_REDE_WIFI";
const char* password = "SUA_SENHA_WIFI";

// ===================== ESTRUTURA DO CABEÇALHO BINÁRIO (PACKED) =====================
#define SYNC_BYTE1 0xAA
#define SYNC_BYTE2 0x55

struct __attribute__((packed)) CSIHeader {
    uint8_t  magic1;       // 0xAA (Sincronismo 1)
    uint8_t  magic2;       // 0x55 (Sincronismo 2)
    uint32_t seq;          // Número de sequência incremental do pacote
    int8_t   rssi;         // RSSI da recepção em dBm
    uint16_t payload_len;  // Comprimento dos dados CSI em bytes (subportadoras * 2)
};

volatile uint32_t g_seq_num = 0;
WiFiUDP g_udp; // Alocado globalmente para economizar a pilha (stack) da tarefa

// ===================== CALLBACK DE RECEPÇÃO DE CSI (EXCLUSIVO DE RÁDIO) =====================
void wifi_csi_rx_cb(void *ctx, wifi_csi_info_t *info) {
    if (!info || !info->buf || info->len <= 0) return;

    uint16_t payload_len = info->len;
    if (payload_len > 256) return; // Trava de segurança contra estouro

    CSIHeader hdr;
    hdr.magic1      = SYNC_BYTE1;
    hdr.magic2      = SYNC_BYTE2;
    hdr.seq         = g_seq_num++;
    hdr.rssi        = info->rx_ctrl.rssi;
    hdr.payload_len = payload_len;

    int8_t *payload_ptr = info->buf;

    // 1. Calcula Checksum (Soma dos bytes do cabeçalho + payload)
    uint8_t checksum = 0;
    uint8_t *hdr_bytes = (uint8_t*)&hdr;
    for (size_t i = 0; i < sizeof(CSIHeader); i++) {
        checksum += hdr_bytes[i];
    }
    for (uint16_t i = 0; i < payload_len; i++) {
        checksum += (uint8_t)payload_ptr[i];
    }

    // 2. Transmissão imediata da estrutura binária via Serial (921.600 bps)
    Serial.write((uint8_t*)&hdr, sizeof(CSIHeader));
    Serial.write((uint8_t*)payload_ptr, payload_len);
    Serial.write(checksum);
}

// ===================== TAREFA DE TRÁFEGO UDP (RODA NO CORE 0 A ~30 HZ) =====================
void ping_traffic_task(void *pvParameters) {
    g_udp.begin(12345);

    while (true) {
        IPAddress gateway = WiFi.gatewayIP();
        if (gateway != IPAddress(0, 0, 0, 0)) {
            g_udp.beginPacket(gateway, 9); // Envia datagrama UDP para a porta 9 (Discard)
            g_udp.write((uint8_t)0);
            g_udp.endPacket();
        }
        vTaskDelay(pdMS_TO_TICKS(30)); // Ajustado para 30 ms (~33 Hz) para evitar sobrecarga de rede
    }
}

// ===================== SETUP INICIAL DO HARDWARE =====================
void setup() {
    Serial.begin(921600);
    delay(500);

    // 1. Conexão Wi-Fi no Roteador Archer GX90
    WiFi.mode(WIFI_STA);
    WiFi.begin(ssid, password);

    while (WiFi.status() != WL_CONNECTED) {
        delay(200);
    }

    // 2. Desativa o economizador de energia (Modem Sleep)
    WiFi.setSleep(false);

    // 3. Ativa o Modo Promíscuo para capturar todos os quadros do rádio
    ESP_ERROR_CHECK(esp_wifi_set_promiscuous(true));
    wifi_promiscuous_filter_t filter = { .filter_mask = WIFI_PROMIS_FILTER_MASK_ALL };
    ESP_ERROR_CHECK(esp_wifi_set_promiscuous_filter(&filter));

    // 4. Configuração do Motor de CSI da Espressif
    wifi_csi_config_t csi_config = {
        .lltf_en           = true,
        .htltf_en          = true,
        .stbc_htltf2_en    = true,
        .ltf_merge_en      = true,
        .channel_filter_en = true,
        .manu_scale        = false,
    };

    ESP_ERROR_CHECK(esp_wifi_set_csi_config(&csi_config));
    ESP_ERROR_CHECK(esp_wifi_set_csi_rx_cb(wifi_csi_rx_cb, NULL));
    ESP_ERROR_CHECK(esp_wifi_set_csi(true));

    // 5. Inicia a tarefa UDP aumentando a stack para 4096 bytes (Evita Stack Overflow / Canary)
    xTaskCreatePinnedToCore(
        ping_traffic_task,
        "ping_traffic",
        4096, // Aumentado de 2048 para 4096 bytes
        NULL,
        1,
        NULL,
        0 // Core 0
    );
}

// ===================== LOOP PRINCIPAL =====================
void loop() {
    vTaskDelay(pdMS_TO_TICKS(1000));
}
