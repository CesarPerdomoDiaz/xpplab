#include "auto_scope.h"
#include <math.h>
#include <string.h>
#include "extra.h"
#include "my_rhs.h"
#include "parserslow.h"

extern int NODE, FIX_VAR, METHOD, NFlags, TORUS, DelayFlag, NKernel, NMarkov;
extern int NWiener, nsvar, naeqn, nderived, n_network, NTable, NFUN;
extern int *my_ode[], *ufun[], narg_fun[];
extern int (*rhs)();
extern int NUPAR;
extern char upar_names[MAXPAR][11];

enum operand { STATE, CONSTANT, NATURAL_LITERAL };

/* Classify the parser's actual RPN, whose variable 0 is time. A function
   argument can carry state. A fixed expression can read only state and
   earlier fixed expressions, matching my_rhs's evaluation order. Unknown
   operations, indirect reads and side effects cannot establish autonomy. */
static int smooth_rhs(const int *code, int last_variable, int nargs,
                      int depth, int *budget, const char *parameters, int screen)
{
    enum operand stack[200];  /* capacity of XPPAUT's RPN value stack */
    int size = 0;
    if (!code || depth > 16) return 0;
    while (--*budget > 0) {
        int op = *code++;
        if (op == ENDEXP) return nargs < 0 && size == 1;
        if (op == ENDFUN)
            return nargs >= 0 && *code == nargs && code[1] == ENDEXP && size == 1;
        if (op == NUMSYM) {
            /* eval_rpn stores the two int words in reverse memory order. */
            int words[2] = {code[1], code[0]};
            double value;
            if (size == 200 || sizeof(words) != sizeof(value)) return 0;
            memcpy(&value, words, sizeof(value));
            if (!isfinite(value)) return 0;
            code += 2;
            stack[size++] = value >= 0 && floor(value) == value ? NATURAL_LITERAL : CONSTANT;
            continue;
        }
        int index = op % MAXTYPE;
        switch (op / MAXTYPE) {
        case CONTYPE:
            if (size == 200 || index >= MAXPAR || !parameters[index]) return 0;
            stack[size++] = CONSTANT;
            break;
        case VARTYPE:
            if (size == 200 || index < 1 || index > last_variable) return 0;
            stack[size++] = STATE;
            break;
        case USTACKTYPE:
            if (size == 200 || index >= nargs) return 0;
            stack[size++] = STATE;
            break;
        case FUN1TYPE:
            /* sin, cos, atan, sinh, tanh, cosh, exp, negation, erf, erfc */
            if (!size || !(index == 0 || index == 1 || (index >= 5 && index <= 8) ||
                           index == 10 || index == 14 || index == 21 || index == 22 ||
                           /* Only the screen also accepts sqrt of a literal
                              nonnegative integer, e.g. a fixed frequency. */
                           (screen && index == 13 && stack[size-1] == NATURAL_LITERAL))) return 0;
            if (stack[size-1] != STATE) stack[size-1] = CONSTANT;
            break;
        case FUN2TYPE:
            if (size < 2) return 0;
            /* +, -, *, division by state-independent expressions, and
               nonnegative literal powers. A general quotient or power can
               have singularities or cusps on the orbit. */
            if (!(index <= 2 || (index == 3 && stack[size-1] != STATE) ||
                                (index == 5 && stack[size-1] == NATURAL_LITERAL))) return 0;
            --size;
            stack[size-1] = stack[size-1] == STATE || stack[size] == STATE ? STATE : CONSTANT;
            break;
        case UFUNTYPE: {
            int count = *code++;
            if (index >= NFUN || count < 0 || count > size || count != narg_fun[index] ||
                !smooth_rhs(ufun[index], last_variable, count, depth+1, budget, parameters, screen)) return 0;
            size -= count;
            if (size == 200) return 0;
            stack[size++] = STATE;
            break;
        }
        default:
            return 0;
        }
    }
    return 0;
}

static int smooth_flow(int screen)
{
    if (NODE < 2 || METHOD == 0 || rhs != my_rhs || NFlags || TORUS ||
        DelayFlag || NKernel || NMarkov || NWiener || nsvar || naeqn || nderived ||
        n_network || NTable || xpp_has_external_rhs()) return 0;
    /* CONTYPE also encodes mutable animator inputs and the sum index. */
    char parameters[MAXPAR] = {0};
    int pi = get_param_index("PI");
    if (pi >= 0 && pi < MAXPAR) parameters[pi] = 1;
    for (int i = 0; i < NUPAR; ++i) {
        int index = get_param_index(upar_names[i]);
        if (index >= 0 && index < MAXPAR) parameters[index] = 1;
    }
    int budget = 16384;  /* bound expansion of nested user functions */
    for (int i = NODE; i < NODE + FIX_VAR; ++i)
        if (!smooth_rhs(my_ode[i], i, -1, 0, &budget, parameters, screen)) return 0;
    for (int i = 0; i < NODE; ++i)
        if (!smooth_rhs(my_ode[i], NODE + FIX_VAR, -1, 0, &budget, parameters, screen)) return 0;
    return 1;
}

int xpps_planar_flow_supported(void)
{
    return NODE == 2 && smooth_flow(0);
}

int xpps_floquet_flow_supported(void)
{
    return smooth_flow(1);
}
