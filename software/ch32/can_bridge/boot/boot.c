#include "debug.h"
#include "usb_lib.h"
#include "hw_config.h"
#include "ring_buffer.h"
#include "ws2812.h"
#include "iap.h"
#include <string.h>

#define APP 0x08004000u
#define META 0x0800f000u
#define PAGE 4096u
#ifdef PCB_V2
#define MAGIC 0x324c434fu  /* OCL2 */
#else
#define MAGIC 0x314c434fu  /* OCL1, CH32V203C8 bridge at offset 0x4000 */
#endif
#define CHUNK 512u
typedef struct { uint32_t magic, size, crc; } header_t;
#define RECORD ((const volatile header_t *)META)

ring_buffer_t g_usb_rx_ring;
extern int usb_cdc_send(const uint8_t *, uint16_t);
void tim2_init(void);

static uint32_t crc32(const void *ptr, unsigned n)
{
    const uint8_t *p = ptr;
    uint32_t crc = ~0u;
    while (n--) {
        crc ^= *p++;
        for (int i = 0; i < 8; i++)
            crc = (crc >> 1) ^ ((crc & 1) ? 0xedb88320u : 0);
    }
    return ~crc;
}

static int sane(header_t h)
{
    return h.magic == MAGIC && h.size >= 512 && h.size <= META - APP && !(h.size & 3);
}

static int valid(header_t h)
{
    return sane(h) && *(volatile uint32_t *)(APP + 4) == APP - FLASH_BASE &&
           crc32((const void *)APP, h.size) == h.crc;
}

/* Called from reset assembly before PLL, interrupts or USB are configured. */
void boot_dispatch(void)
{
    int stay = IAP_REQUEST[0] == IAP_KEY && IAP_REQUEST[1] == ~IAP_KEY;
    IAP_REQUEST[0] = IAP_REQUEST[1] = 0;
#ifdef PCB_V2
    /* SW3 selects a mode, never force IAP based on its position. */
    if (!stay && valid(*RECORD))
#else
    RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOB, ENABLE);
    GPIO_InitTypeDef key = {.GPIO_Pin = GPIO_Pin_4, .GPIO_Mode = GPIO_Mode_IPU};
    GPIO_Init(GPIOB, &key);
    for (volatile int i = 0; i < 500; ++i) {}
    if (!stay && GPIO_ReadInputDataBit(GPIOB, GPIO_Pin_4) && valid(*RECORD))
#endif
        ((void (*)(void))(APP - FLASH_BASE))();
    SystemInit();
}

static void led(uint32_t color)
{
    ws2812_set_packed(color);
    ws2812_update();
}

static int program(uint32_t addr, uint32_t word)
{
    return FLASH_ProgramWord(addr, word) == FLASH_COMPLETE &&
           *(volatile uint32_t *)addr == word;
}

static header_t image;
static unsigned offset;

/* ! hex(offset LE, [header if offset=0], payload, crc32 LE) LF */
static int block(uint32_t *words, unsigned bytes)
{
    if (bytes < 12 || crc32(words, bytes - 4) != words[bytes / 4 - 1]) return 0;
    unsigned at = *words++;
    bytes -= 8;
    if (!at) {
        if (bytes != sizeof(image) + CHUNK) return 0;
        memcpy(&image, words, sizeof(image));
        words += sizeof(image) / 4;
        bytes -= sizeof(image);
        if (!sane(image) || words[1] != APP - FLASH_BASE) return 0;
        offset = 0;
        /* Erased words on this part can read back as 0xe339e339. */
        if (FLASH_ErasePage(META) != FLASH_COMPLETE || RECORD->magic == MAGIC) return 0;
        led(0x101000);
    }
    if (at != offset || at >= image.size || bytes > CHUNK ||
        bytes > image.size - at || (bytes != CHUNK && at + bytes != image.size)) return 0;
    if (!(at % PAGE) && FLASH_ErasePage(APP + at) != FLASH_COMPLETE) return 0;
    for (unsigned i = 0; i < bytes; i += 4)
        if (!program(APP + at + i, words[i / 4])) return 0;
    offset += bytes;
    return 1;
}

static int commit(void)
{
    return offset && offset == image.size && valid(image) &&
           program(META + 4, image.size) && program(META + 8, image.crc) &&
           program(META, MAGIC) && valid(*RECORD);
}

static void reply(const char *s)
{
    usb_cdc_send((const uint8_t *)s, strlen(s));
}

static void process(char *line, unsigned n)
{
    static uint32_t packet[CHUNK / 4 + 5];
    int ok = 0;
    int finish = !strcmp(line, "commit");
    if (!strcmp(line, "{\"cmd\":\"get_info\"}")) {
#ifdef PCB_V2
        reply("{\"type\":\"info\",\"firmware\":\"ocl-v203-iap\",\"version\":\"2\",\"hw_version\":\"2.0\"}\n");
#else
        reply("{\"type\":\"info\",\"firmware\":\"ocl-v203-iap\",\"version\":\"1\"}\n");
#endif
        return;
    }
    if (finish) {
        FLASH_Unlock();
        ok = commit();
        FLASH_Lock();
    } else if (n && line[0] == '!' && (n - 1) % 8 == 0) {
        unsigned bytes = (n - 1) / 2;
        if (bytes > sizeof packet) goto fail;
        for (unsigned i = 0; i < bytes * 2; ++i) {
            char c = line[i + 1];
            unsigned digit = c >= '0' && c <= '9' ? c - '0' :
                             c >= 'a' && c <= 'f' ? c - 'a' + 10 : 16;
            if (digit > 15) goto fail;
            uint8_t *p = (uint8_t *)packet + i / 2;
            if (i & 1) *p |= digit;
            else *p = digit << 4;
        }
        FLASH_Unlock();
        ok = block(packet, bytes);
        FLASH_Lock();
    }
    if (ok) {
        reply(finish ? "DONE\n" : "OK\n");
        if (finish) {
            Delay_Ms(100);
            NVIC_SystemReset();
        }
        return;
    }
fail:
    offset = 0;
    led(WS2812_RED);
    reply("ERR\n");
}

int main(void)
{
    NVIC_PriorityGroupConfig(NVIC_PriorityGroup_1);
    SystemCoreClockUpdate();
    Delay_Init();
    RCC_APB2PeriphClockCmd(RCC_APB2Periph_GPIOA, ENABLE);
    GPIO_SetBits(GPIOA, GPIO_Pin_2);
    GPIO_InitTypeDef standby = {.GPIO_Pin = GPIO_Pin_2, .GPIO_Speed = GPIO_Speed_2MHz,
                               .GPIO_Mode = GPIO_Mode_Out_PP};
    GPIO_Init(GPIOA, &standby);
    ws2812_init();
    led(0x001010);
    ring_buffer_init(&g_usb_rx_ring);
    tim2_init();
    Set_USBConfig();
    USB_Init();
    USB_Interrupts_Config();
    static char line[2 * (CHUNK + 20) + 2];
    unsigned n = 0;
    for (;;) {
        uint8_t c;
        if (!ring_buffer_read(&g_usb_rx_ring, &c)) continue;
        if (c == '\n') {
            if (n) {
                line[n] = 0;
                process(line, n);
            }
            n = 0;
        } else if (n < sizeof(line) - 1) line[n++] = c;
        else line[0] = '?';
    }
}
