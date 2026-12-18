/*
 * Offline PIC16F877A interpreter for repeated reset and interruption tests.
 * Build with a C99 compiler, for example
 *     cc -std=c99 -O3 -fPIC -shared tools/omf_fast.c -o /tmp/omf_fast.so
 *
 * This translation unit owns one CPU. No file, serial, or device access.
 * Steps count instructions, not oscillator cycles. UART input is queued and
 * writes complete instantly. A reset loses the volatile four-word latches.
 * This models interruptions between instructions, never within a flash pulse.
 */
#include <stdint.h>
#include <string.h>

#ifdef _WIN32
#define API __declspec(dllexport)
#else
#define API
#endif

enum {
    WORDS = 8192, PC_MASK = WORDS - 1, FIFO_SIZE = 65536,
    ARGUMENT = -1, OPCODE = -2, REGISTER = -3, STACK = -4,
    UNLOCK = -5, PROTECTED = -6, BAD_ROW = -7, NO_TX = -8, MISSING_NOP = -9
};

enum {
    INDF = 0x00, PCL = 0x02, STATUS = 0x03, FSR = 0x04,
    PCLATH = 0x0a, INTCON = 0x0b, PIR1 = 0x0c, PIR2 = 0x0d,
    TMR1L = 0x0e, TMR1H = 0x0f, T1CON = 0x10,
    RCSTA = 0x18, TXREG = 0x19, RCREG = 0x1a,
    TRISA = 0x85, TRISB = 0x86, TRISC = 0x87, TRISD = 0x88, TRISE = 0x89,
    PIE1 = 0x8c, PIE2 = 0x8d, TXSTA = 0x98, SPBRG = 0x99,
    EEDATA = 0x10c, EEADR = 0x10d, EEDATH = 0x10e, EEADRH = 0x10f,
    EECON1 = 0x18c, EECON2 = 0x18d
};
enum { C = 1, DC = 2, Z = 4, RD = 1, WR = 2, WREN = 4, EEPGD = 128 };

static uint16_t flash[WORDS];
static uint8_t input[FIFO_SIZE];
static struct {
    uint8_t ram[512], w;
    uint16_t pc, stack[8], row[4], row_base;
    unsigned depth, latched, key, rows, wait_nops;
    int head, tail, sent, fault;
} cpu;

API void reset_cpu(const uint16_t *words)
{
    memset(&cpu, 0, sizeof cpu);
    if (!words) {
        cpu.fault = ARGUMENT;
        return;
    }
    memcpy(flash, words, sizeof flash);
    cpu.ram[STATUS] = 0x18;
    memset(cpu.ram + TRISA, 0xff, 5);
}

API void copy_words(uint16_t *out) { if (out) memcpy(out, flash, sizeof flash); }
API int get_pc(void) { return cpu.pc; }
API int get_tx_count(void) { return cpu.sent; }
API int get_rx_pending(void) { return cpu.tail - cpu.head; }
API int get_rows_written(void) { return (int)cpu.rows; }

/* Decode direct and indirect file addresses onto the same physical map.
 * INDF pointing at any alias of itself reads zero and discards writes. */
static inline int address(unsigned f)
{
    unsigned a = f ? ((cpu.ram[STATUS] & 0x60u) << 2) | f
                   : ((cpu.ram[STATUS] & 0x80u) << 1) | cpu.ram[FSR];
    unsigned low = a & 127;
    if (low >= 0x70 || low == INDF || low == PCL || low == STATUS ||
        low == FSR || low == PCLATH || low == INTCON)
        return (int)low;
    if (low >= 0x20 || (a >= 0x110 && low >= 0x10))
        return (int)a;
    switch (a) {
    case 0x186: return TRISB;
    case PIR1: case PIR2: case TMR1L: case TMR1H: case T1CON:
    case RCSTA: case TXREG: case RCREG:
    case TRISA: case TRISB: case TRISC: case TRISD: case TRISE:
    case PIE1: case PIE2: case TXSTA: case SPBRG:
    case EEDATA: case EEADR: case EEDATH: case EEADRH:
    case EECON1: case EECON2:
        return (int)a;
    default:
        return REGISTER;
    }
}

static inline uint8_t read_file(int a)
{
    switch (a) {
    case INDF: case EECON2: return 0;
    case PCL: return (uint8_t)cpu.pc;
    case PIR1:
        return (cpu.ram[PIR1] & ~0x30) | 0x10 | (cpu.head < cpu.tail ? 0x20 : 0);
    case TXSTA: return cpu.ram[TXSTA] | 2;  /* TRMT */
    case RCREG:
        if (cpu.head < cpu.tail)
            cpu.ram[RCREG] = input[cpu.head++];
        break;
    }
    return cpu.ram[a];
}

/* Only the program-memory path is modeled. Never substitute data EEPROM.
 * A fourth write commits the entire row. Reject sequences that would mix
 * stale latch contents, cross a row, or touch either protected interval. */
static inline int program_access(uint8_t control)
{
    unsigned a = cpu.ram[EEADR] | ((unsigned)cpu.ram[EEADRH] << 8);
    unsigned mode = control & (RD | WR);
    if (mode) {
        if (!(control & EEPGD) || mode == (RD | WR))
            return UNLOCK;
        if (a >= WORDS)
            return PROTECTED;
        if (mode == RD) {
            cpu.ram[EEDATA] = (uint8_t)flash[a];
            cpu.ram[EEDATH] = (flash[a] >> 8) & 63;
        } else {
            if (a < 4 || a >= 0x1e88)
                return PROTECTED;
            if (!(control & WREN) || !(cpu.ram[EECON1] & WREN) || cpu.key != 3)
                return UNLOCK;
            cpu.key = 0;
            if (!cpu.latched)
                cpu.row_base = (uint16_t)(a & ~3u);
            if (a != cpu.row_base + cpu.latched)
                return BAD_ROW;
            cpu.row[cpu.latched++] = cpu.ram[EEDATA] | ((cpu.ram[EEDATH] & 63) << 8);
            if (cpu.latched == 4) {
                memcpy(flash + cpu.row_base, cpu.row, sizeof cpu.row);
                cpu.latched = 0;
                cpu.rows++;
                cpu.ram[PIR2] |= 0x10;  /* EEIF */
            }
        }
        /* Require the two documented padding instructions, even though
         * this model has no physical program-memory bus to contend with. */
        cpu.wait_nops = 2;
    }
    cpu.ram[EECON1] = control & 0x8c;
    return 0;
}

static inline int write_file(int a, uint8_t value, unsigned char *tx, int limit)
{
    switch (a) {
    case INDF: return 0;
    case RCREG: return REGISTER;
    case PCL:
        cpu.pc = ((cpu.ram[PCLATH] & 31) << 8) | value;
        return 0;
    case PCLATH: value &= 31; break;
    case STATUS: value = (value & ~0x18) | (cpu.ram[STATUS] & 0x18); break;
    case TXREG:
        if (cpu.sent >= limit)
            return NO_TX;
        tx[cpu.sent++] = value;
        break;
    case EECON2:
        if (!cpu.key && value == 0x55)
            cpu.key = 1;
        else if (cpu.key == 2 && value == 0xaa)
            cpu.key = 3;
        else
            return UNLOCK;
        return 0;
    case EECON1: return program_access(value);
    }
    cpu.ram[a] = value;
    return 0;
}

static inline uint8_t zero(uint8_t result)
{
    cpu.ram[STATUS] = (cpu.ram[STATUS] & ~Z) | (result ? 0 : Z);
    return result;
}

/* Subtraction uses A + complement(B) + 1, with carry meaning no borrow. */
static inline uint8_t arithmetic(unsigned a, unsigned b, unsigned subtract)
{
    if (subtract)
        b ^= 255;
    unsigned result = a + b + subtract;
    unsigned low = (a & 15) + (b & 15) + subtract;
    cpu.ram[STATUS] = (cpu.ram[STATUS] & ~(C | DC)) |
                      (result > 255 ? C : 0) | (low > 15 ? DC : 0);
    return zero((uint8_t)result);
}

static inline int pop(void)
{
    if (!cpu.depth)
        return STACK;
    cpu.pc = cpu.stack[--cpu.depth];
    return 0;
}

static inline int step(unsigned op, unsigned char *tx, int limit)
{
    if (cpu.wait_nops) {
        cpu.wait_nops--;
        return (op & ~0x60u) == 0 ? 0 : MISSING_NOP;
    }
    /* After the first key, require adjacent MOVLW 0xaa, MOVWF EECON2,
     * BSF EECON1,WR. The bank is checked by the effective address decoder. */
    if (cpu.key) {
        if (cpu.key == 1 && (op & 0x3cff) == 0x30aa)
            cpu.key = 2;
        else if (!((cpu.key == 2 && op == 0x008d) || (cpu.key == 3 && op == 0x148c)))
            return UNLOCK;
    }

    if (op >= 0x2000) {
        if (op < 0x3000) {
            if (!(op & 0x800)) {
                if (cpu.depth >= 8)
                    return STACK;
                cpu.stack[cpu.depth++] = cpu.pc;
            }
            cpu.pc = ((cpu.ram[PCLATH] & 0x18) << 8) | (op & 0x7ff);
            return 0;
        }
        uint8_t k = (uint8_t)op;
        switch ((op >> 8) & 15) {
        case 0: case 1: case 2: case 3: cpu.w = k; break;
        case 4: case 5: case 6: case 7: cpu.w = k; return pop();
        case 8: cpu.w = zero(cpu.w | k); break;
        case 9: cpu.w = zero(cpu.w & k); break;
        case 10: cpu.w = zero(cpu.w ^ k); break;
        case 12: case 13: cpu.w = arithmetic(k, cpu.w, 1); break;
        case 14: case 15: cpu.w = arithmetic(k, cpu.w, 0); break;
        default: return OPCODE;
        }
        return 0;
    }
    if (op < 0x80) {
        if ((op & ~0x60u) == 0)   /* NOP */
            return 0;
        if (op == 8 || op == 9) {
            if (op == 9)
                cpu.ram[INTCON] |= 0x80;
            return pop();
        }
        if (op == 0x64) {         /* CLRWDT */
            cpu.ram[STATUS] |= 0x18;
            return 0;
        }
        return OPCODE;
    }
    if ((op & 0x3f80) == 0x0100) { /* CLRW */
        cpu.w = zero(0);
        return 0;
    }

    int a = address(op & 127);
    if (a < 0)
        return a;
    if (op < 0x100)
        return write_file(a, cpu.w, tx, limit); /* MOVWF */
    if (op >= 0x1000) {
        uint8_t value = read_file(a);
        unsigned bit = 1u << ((op >> 7) & 7);
        switch ((op >> 10) & 3) {
        case 0: return write_file(a, value & ~bit, tx, limit); /* BCF */
        case 1: return write_file(a, value | bit, tx, limit);  /* BSF */
        case 2: if (!(value & bit)) cpu.pc = (cpu.pc + 1) & PC_MASK; break;
        case 3: if (value & bit) cpu.pc = (cpu.pc + 1) & PC_MASK; break;
        }
        return 0;
    }

    unsigned kind = op >> 8;
    uint8_t v = kind == 1 ? 0 : read_file(a);
    uint8_t result;
    switch (kind) {
    case 1: result = zero(0); break;                       /* CLRF */
    case 2: result = arithmetic(v, cpu.w, 1); break;       /* SUBWF */
    case 3: result = zero(v - 1); break;
    case 4: result = zero(v | cpu.w); break;
    case 5: result = zero(v & cpu.w); break;
    case 6: result = zero(v ^ cpu.w); break;
    case 7: result = arithmetic(v, cpu.w, 0); break;
    case 8: result = zero(v); break;
    case 9: result = zero(~v); break;
    case 10: result = zero(v + 1); break;
    case 11: case 15:                                     /* DECFSZ / INCFSZ */
        result = kind == 11 ? v - 1 : v + 1;
        if (!result)
            cpu.pc = (cpu.pc + 1) & PC_MASK;
        break;
    case 12: case 13: {                                   /* RRF / RLF */
        unsigned carry = cpu.ram[STATUS] & C;
        result = kind == 12 ? (v >> 1) | (carry << 7) : (v << 1) | carry;
        cpu.ram[STATUS] = (cpu.ram[STATUS] & ~C) | (kind == 12 ? v & 1 : v >> 7);
        break;
    }
    case 14: result = (v << 4) | (v >> 4); break;         /* SWAPF */
    default: return OPCODE;
    }
    if (!(op & 0x80)) {
        cpu.w = result;
        return 0;
    }
    /* STATUS cannot overwrite its own ALU flags on flag-setting instructions. */
    if (a == STATUS && kind != 11 && kind != 14 && kind != 15)
        result = (result & ~7) | (cpu.ram[STATUS] & 7);
    return write_file(a, result, tx, limit);
}

/* Append input and resume the same CPU. Return 1 when exactly tx_limit bytes
 * have been produced by THIS call, the application entry PC on handoff, 0
 * on instruction-budget exhaustion, or a negative fault. A zero output limit
 * asserts that no bytes should be sent. Reset after a CPU fault. */
API int run_cpu(const unsigned char *rx, int rx_len, unsigned char *tx,
                int tx_limit, int instruction_limit)
{
    cpu.sent = 0;
    if (cpu.fault)
        return cpu.fault;
    if (rx_len < 0 || tx_limit < 0 || instruction_limit < 0 ||
        (rx_len && !rx) || (tx_limit && !tx) ||
        rx_len > FIFO_SIZE - get_rx_pending())
        return ARGUMENT;
    if (rx_len) {
        if (cpu.head == cpu.tail)
            cpu.head = cpu.tail = 0;
        else if (cpu.tail + rx_len > FIFO_SIZE) {
            memmove(input, input + cpu.head, (size_t)get_rx_pending());
            cpu.tail -= cpu.head;
            cpu.head = 0;
        }
        memcpy(input + cpu.tail, rx, (size_t)rx_len);
        cpu.tail += rx_len;
    }

    for (;;) {
        if (cpu.pc == 0x1800 || cpu.pc == 0x1825)
            return cpu.pc;
        if (!instruction_limit--)
            return 0;
        unsigned at = cpu.pc;
        cpu.pc = (cpu.pc + 1) & PC_MASK;
        int error = step(flash[at] & 0x3fff, tx, tx_limit);
        if (error < 0) {
            cpu.pc = (uint16_t)at;
            return cpu.fault = error;
        }
        if ((cpu.ram[T1CON] & 1) && !++cpu.ram[TMR1L] && !++cpu.ram[TMR1H])
            cpu.ram[PIR1] |= 1;
        if (tx_limit && cpu.sent == tx_limit)
            return 1;
    }
}
