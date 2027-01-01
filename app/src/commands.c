/* Commands typed in the command window. Toolbar buttons and XPPAUT's
   keyboard commands run through here too, so both always behave alike. */
#include "rust_experiment.h"
#include <ctype.h>
#include <limits.h>
#include <math.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#include <SDL3/SDL.h>

#include "actions.h"
#include "app.h"
#include "toolboxes.h"
#include "study.h"
#include "project.h"
#include "channel.h"
#include "docs.h"
#include "export.h"
#include "pyconsole.h"
#include "pyfetch.h"

void ui_show_help(App *a, const char *page);

/* Every command of the command window. `help` is generated from this table,
   and so is the command palette. A command with args needs more than its
   name; detail is more text for `help`, or NULL. */
const CommandInfo app_command_table[] = {
    {"run", "[backend c|rust]", "Integrate from current values, or select the Run button backend.", "I G", NEED_MODEL},
    {"rust", "[open | set NAME=VALUE | run | wait | cancel | export FILE]", "Open or control the native Rust experiment window.", NULL, NEED_MODEL},
    {"toolbox", "[list | run ID NAME=VALUE ... | status | cancel]", "Manage installed trajectory analyses.", NULL, NEED_NONE},
    {"study", "open FILE | compare FILE | back | cell R C | export FILE | close", "Inspect a saved grid or basin study and export every cell.", NULL, NEED_NONE,
     "Open grid and basin studies from JSON. Rows and columns start at 1. Run projects: study projects | pin NAME | diff N | restore N | check | save FILE.xpplab | inspect FILE.xpplab | cancel."},
    {"continue", NULL, "Integrate further from the end of the last run and append to it.", "C C", NEED_RUN, "continue [TIME] integrates for TIME more."},
    {"set", "NAME=VALUE ...", "Set parameters, initial values or options (total, meth, ...).", NULL, NEED_MODEL, "e.g.  set I=0.5 total=200 meth=stiff"},
    {"get", "NAME", "Show the value of a variable, parameter or option.", NULL, NEED_MODEL},
    {"whos", NULL, "List the variables and parameters.", NULL, NEED_MODEL},
    {"ic last", NULL, "Start the next run where the last one ended.", "I L", NEED_RUN},
    {"ic shift", NULL, "Start the next run where the last ended, and let time go on from there.", "I S", NEED_RUN},
    {"ic read", "FILE", "Read initial values from a file, one number per variable.", NULL, NEED_MODEL, "ic write FILE saves them."},
    {"ic write", "FILE", "Write the initial values to a file.", NULL, NEED_MODEL},
    {"ic", "NAME = FORMULA", "Set a variable, or a range u[1..20] with [j] for the index, from a formula.", NULL, NEED_MODEL},
    {"click", "X Y", "Start a run at a point of the phase plane, as a click does.", NULL, NEED_MODEL},
    {"eq", "[inspect [N]]", "Find an equilibrium or check a saved root and its stability.", "S G", NEED_MODEL,
     "eq starts at the initial values. eq inspect [N] opens the latest result or a displayed point by number."},
    {"eq all", NULL, "Find every equilibrium in the phase plane's window from random guesses.", NULL, NEED_MODEL, "eq all [GUESSES] sets the number of random guesses (Sing pts > Monte Carlo)."},
    {"nullclines", NULL, "Draw the nullclines in the phase plane.", "N N", NEED_MODEL, "nullclines off hides them."},
    {"nullclines freeze", NULL, "Keep the nullclines drawn.", "N F", NEED_MODEL, "nullclines freeze PAR FROM TO N keeps them for N values of PAR.\nnullclines show K shows the K-th alone (0: all)."},
    {"nullclines unfreeze", NULL, "Delete the frozen nullclines.", NULL, NEED_MODEL},
    {"nullclines play", NULL, "Step through the frozen nullclines.", NULL, NEED_MODEL},
    {"dirfield", NULL, "Draw the direction field in the phase plane.", "D D", NEED_MODEL, "dirfield off hides it."},
    {"erase", NULL, "Remove the kept curves.", "E", NEED_NONE},
    {"fit", NULL, "Fit every plot's axes to its data (a double-click fits one plot).", "W F", NEED_NONE},
    {"freeze", NULL, "Keep the current curve on the plots.", NULL, NEED_RUN},
    {"use", "SET", "Apply a named parameter set of the model.", NULL, NEED_MODEL},
    {"sets", NULL, "List the model's named parameter sets.", NULL, NEED_MODEL},
    {"auto steady", NULL, "Follow steady states as a parameter varies (AUTO).", NULL, NEED_MODEL},
    {"auto cycle", "[PAR]", "Integrate one period and continue the resulting cycle in PAR.", NULL, NEED_MODEL},
    {"auto from", "LABEL ACTION [PAR2]", "Continue from a labelled point of the diagram: periodic, two, extend, switch, doubling.", NULL, NEED_BRANCH},
    {"auto set", "DS=0.01 ...", "Set AUTO steps, limits, mesh and precision. See help auto set.", NULL, NEED_MODEL},
    {"auto reset", NULL, "Clear the bifurcation diagram.", NULL, NEED_NONE},
    {"auto save", "FILE.auto", "Save the diagram, AUTO's settings and restart data.", NULL, NEED_BRANCH},
    {"auto load", "FILE.auto", "Bring a saved diagram back.", NULL, NEED_MODEL},
    {"auto orbit", "LABEL", "Show the periodic orbit at a point of the diagram as the run.", NULL, NEED_BRANCH},
    {"auto view", "[ROW [only]]", "List traversals or inspect a diagram row. Add only to isolate its traversal.", NULL, NEED_BRANCH},
    {"auto crossing", "[ROW]", "List oscillatory crossings or check the interval ending at this diagram row.", NULL, NEED_BRANCH},
    {"auto doublezero", "LABEL", "Refine a possible double-zero limit of a planar two-parameter Hopf curve.", NULL, NEED_BRANCH},
    {"auto criticality", "LABEL", "Inspect the first Lyapunov coefficient at a smooth planar Hopf point.", NULL, NEED_BRANCH},
    {"auto prepare", "LABEL [INTERVALS]", "Sample a stable periodic orbit for phase analysis.", NULL, NEED_BRANCH},
    {"range", "NAME FROM TO N ...", "Run over a range of a parameter or initial value (also sweep).", NULL, NEED_MODEL, "range NAME FROM TO N [NAME2 FROM2 TO2 [N2]] [VAR|lyap|eq] [continue]\nXPPAUT's Range: N runs over a parameter or initial value. With VAR it plots the maximum and minimum (a brute-force diagram), with lyap the Liapunov exponent; continue starts each run where the last ended; eq follows equilibria over one parameter. Use range inspect ROW to read a trial or its checks, and show range to explore the results. NAME2: a second value too, on a grid of N2 steps, or without N2 along with the first (XPPAUT's 2par range). film [FIGURE] draws each run alone and captures it for the Kinescope (Range's Movie)."},
    {"kinescope capture", NULL, "Take a picture of a figure for the Kinescope.", "K C", NEED_MODEL, "kinescope capture [FIG]: FIG is time, phase, auto or auto2. Also: kinescope stop, show K, save F.gif [MS], frames BASE (PNG files), film [FIG]."},
    {"kinescope play", NULL, "Play the Kinescope's pictures.", "K A", NEED_NONE, "kinescope play [MS] sets the time per picture."},
    {"kinescope clear", NULL, "Delete the Kinescope's pictures.", "K R", NEED_NONE},
    {"py", "CODE", "Run a line of Python in the console.", NULL, NEED_NONE, "xs, np, app and m (the model here) are defined. py alone: the command window takes Python; click py> or type :cmd to go back to commands."},
    {"python", "use PATH | stop | fetch | install PKG", "Choose, stop or download the console's Python.", NULL, NEED_NONE, "python fetch downloads XPP Lab's own Python (once); python install PKG... runs pip for it."},
    {"serve", NULL, "Let Python drive the app (xpplab.app.connect()).", NULL, NEED_NONE, "serve [on|off]. In Python:  app = xpplab.app.connect()"},
    {"many", "N VAR LO HI ...", "Many runs from initial values drawn in a box.", NULL, NEED_MODEL, "many N [seed S] VAR LO HI ... [keep COL LO HI]\nRuns from initial values drawn in a box, kept where COL (e.g. an aux) lies in LO HI; each keeps the global flag that stopped it."},
    {"shoot", NULL, "Runs off the equilibrium along its real eigenvectors, both ways.", NULL, NEED_MODEL, "shoot [eps E] [time T] [unstable|stable|both]  (XPPAUT's sHoot)"},
    {"figure", "new W H | panel K | run X Y | ...", "The Figure window: build a figure for papers.", NULL, NEED_MODEL, "figure new W H [ROWS COLS]\nfigure panel K | grid R C | inset\nAdd series to the selected panel:\nfigure run X Y | many X Y [split] | eq\nfigure diagram Y [x X] [min] [stable|unstable]\n       [steady|orbits] [branch B] [between L1 L2]\nfigure range [max|min] | function F LO HI\n       | curve Y X LO HI\n       | from time|phase|auto|auto2\nText, limits and style:\nfigure title|xlabel|ylabel TEXT\nfigure xlim|ylim LO HI|auto\nfigure style K [color #rrggbb] [line --] [width W]\n       [marker o] [scale SX SY] [label TEXT]\nfigure export FILE.pdf|svg|eps|png [DPI]"},
    {"annotate", "WHERE text|arrow|marker|clear ...", "Add text, an arrow or a marker to a plot, or clear them.", NULL, NEED_NONE, "annotate WHERE text X Y [size PT] [color #rrggbb] TEXT\nannotate WHERE arrow X1 Y1 X2 Y2 | marker X Y [o|s|^|D|x|+|*|.]\nannotate WHERE clear [K]\nsize is in points and color is #rrggbb; arrows and markers take color too. The text is what follows the options, so text that begins with the word size or color needs another word before it.\nWHERE is time, phase, auto, auto2 or figure (the Figure window's panel); positions are in the plot's own units."},
    {"bvp", NULL, "Solve the boundary-value problem (bndry conditions).", NULL, NEED_MODEL, "bvp [tol=T] [maxit=N] [eps=E]: the shooting's tolerance (1e-5), its iterations (20) and the step of its Jacobian (1e-5); they stay until changed."},
    {"ani", "FILE.ani", "Open an XPPAUT animation of the run.", NULL, NEED_MODEL, "ani play, ani stop, ani row N; ani grab X Y X2 Y2 presses a grab point at X Y and releases it at X2 Y2; ani nullclines [PAR N LO HI] draws the nullclines of an xnull/ynull file."},
    {"view3d", "X Y Z", "Show three columns in the 3-D view.", NULL, NEED_RUN, "view3d spin [DEG/S | off], view3d angles TH PHI"},
    {"spectrum", "COL [COL2] [N]", "Power spectral density, cross spectrum or coherence of the last run.", NULL, NEED_RUN, "spectrum COL [COL2] [psd|cross|coherence] [N]: windows of N points."},
    {"fourier", "COL", "Fourier series of a column: cos/sin and amplitude/phase.", NULL, NEED_RUN},
    {"power", "COL", "Fourier series of a column as amplitude and phase.", NULL, NEED_RUN},
    {"hist", "COL [BINS]", "Histogram of a column of the last run.", NULL, NEED_RUN, "hist COL [BINS] [LO HI]"},
    {"hist2d", "X Y [BINS]", "Two-dimensional histogram of two columns.", NULL, NEED_RUN},
    {"xcorr", "COL [COL2] [LAGS]", "Auto- or cross-correlation of the last run.", NULL, NEED_RUN},
    {"mean", "COL", "Mean, deviation and Liapunov exponent of a column.", NULL, NEED_RUN},
    {"lyap_spectrum", "[DURATION [TRANSIENT [INTERVAL [TOLERANCE]]]]", "Full finite-time Lyapunov spectrum from the initial state.", NULL, NEED_MODEL},
    {"ensemble", NULL, "Average many runs of a noisy model: mean and variance at each time.", NULL, NEED_MODEL, "ensemble [N]: stocHastic > Compute; export F.csv analysis saves the mean and variance."},
    {"prc", NULL, "Phase response curves of the limit cycle.", NULL, NEED_MODEL, "prc [TRANSIENT] measures one period. prc stored computes the adjoint of an already stored full period."},
    {"phase", "X Y [DELTA [TMAX]]", "Find the asymptotic phase of a point.", NULL, NEED_RUN},
    {"isochrons", "[COUNT [LENGTH]]", "Compute isochrons of a stored planar cycle.", NULL, NEED_RUN},
    {"hfun", "F1; F2; ...", "H function: the weak-coupling interaction, one per variable.", NULL, NEED_MODEL, "Primed names are the other cell (V'-V)."},
    {"phase_model", "F1; F2; ...", "Interaction functions and phase-locked solutions from a stored cycle.", NULL, NEED_RUN, "Give one coupling formula per variable after computing the adjoint."},
    {"phase_locks", "STRENGTH DETUNING", "Find and classify phase locks of detuned oscillators.", NULL, NEED_RUN, "Use the phase_model coupling formulas and a frequency difference in cycles per unit time."},
    {"phase_compare", "STRENGTH DETUNING LAG A1 A2 FILE", "Compare phase reduction with a full coupled model.", NULL, NEED_RUN, "Use detuning in cycles per time unit. Give both amplitude columns or two dashes."},
    {"fitdata", "FILE VARS COLS PARS", "Fit parameters to data.", NULL, NEED_MODEL, "VARS, COLS and PARS are comma lists, e.g.\nfitdata v.dat V 2 gca,gk"},
    {"linearize", NULL, "A and B at the equilibrium, its eigenvalues and controllability.", NULL, NEED_MODEL, "linearize [at eq|ic] [inputs] P1 P2 ...: A and B at the equilibrium (or the initial values), the eigenvalues, and whether the parameters P1 ... can steer every state (export F.csv analysis saves the table)."},
    {"poles", "P1 P2 ...", "The feedback gain K that gives A - B K these poles.", NULL, NEED_MODEL, "One pole per state: -2, -1+2i, -1-2i."},
    {"lqr", NULL, "The optimal feedback gain for state and input weights.", NULL, NEED_MODEL, "lqr [Q q1 ...] [R r1 ...]: diagonal weights; one number for all alike. linearize sets every weight to 1; weights you do not give stay as they were."},
    {"closedloop", NULL, "Write the closed loop as a model next to this one and open it.", NULL, NEED_MODEL, "closedloop [FILE]: the loop is u = u0 - K (x - x*)."},
    {"locus", "gain LO HI [N]", "Root locus of the closed loop over a gain, a state or a parameter.", NULL, NEED_MODEL, "locus gain LO HI [N]: the poles of A - g B K for N gains g (K from poles). locus feedback INPUT STATE LO HI [N] feeds one state back; locus par P LO HI [N] follows the equilibrium as P changes (export F.csv locus saves it)."},
    {"open", "FILE", "Open a model file.", NULL, NEED_NONE},
    {"new", "[TEMPLATE]", "Start a new model from a template.", NULL, NEED_NONE},
    {"builder", "PAR|INIT|EXPRESSION|UNDO|REDO|CHECK|WRITE", "Edit or export the model source in the editor.", NULL, NEED_NONE},
    {"save", NULL, "Save the model in the editor and reload it.", NULL, NEED_NONE},
    {"export", "FILE.csv [WHAT]", "Save data as CSV or MATLAB .mat, or a figure as SVG or PNG.", NULL, NEED_NONE, "export FILE.csv [auto|auto-evidence|range|range-evidence|analysis|equilibria|nullclines|locus]: the last run, or the bifurcation diagram, a range, the analysis, the last eq all, or the nullclines shown and frozen. FILE.mat writes a MATLAB file (not for linearize). export FILE.svg|png [time|phase|auto|auto2] saves a figure; .png as it looks on screen."},
    {"script", "FILE.py", "Save the session as a Python script that repeats it.", NULL, NEED_NONE},
    {"echo", "on | off", "Show each action as Python in the command window, or not.", NULL, NEED_NONE},
    {"show", "WINDOW", "Bring a window forward (time, phase, auto, editor, data, ...).", NULL, NEED_NONE, "WINDOW: time, phase, auto, editor, data, analysis, 3d, animator, diagnostics, help, console, workspace, models, array, range, study, kinescope, figure. The start of a window name is enough. show diagnostics opens the run report. show python opens the Workspace's Python tab."},
    {"hide", "WINDOW", "Close a window.", NULL, NEED_NONE, "WINDOW is as for show, except kinescope, figure and python."},
    {"layout", "side | tabs", "The phase plane beside the time series, or all plots in tabs.", NULL, NEED_NONE},
    {"theme", "dark | light", "Switch the colour theme.", NULL, NEED_NONE},
    {"help", NULL, "List the commands, or open a manual page (help TOPIC).", NULL, NEED_NONE, "help COMMAND prints that command's entry; help PAGE opens a manual page. A word that is both, such as auto, does both."},
    {"doc", "NAME", "Open the reference page of a command or action.", NULL, NEED_NONE, "doc auto steady opens the page of Follow steady states: what it does, every form of the command, worked examples, each setting, and what to do when it fails. doc alone opens the index of the reference; another name of a command (doc sweep) opens that command's page."},
    {"palette", NULL, "Open the command palette.", MOD "Shift+P", NEED_NONE, "palette run runs the first match of the text, palette list lists everything it finds, palette search TEXT shows the best five matches without running any, palette enter acts on the open palette as Enter does (it needs the app's window)."},
    {"clear", NULL, "Clear the command window.", NULL, NEED_NONE, "Also clc."},
    {"quit", NULL, "Leave the app.", "F Q", NEED_NONE, "Also exit."},
};
const int app_ncommands = (int)(sizeof app_command_table / sizeof app_command_table[0]);

static char *skip_space(char *s);

/* ---- help, generated from the table ---------------------------------------- */

enum { HELP_INDENT = 27, HELP_WIDTH = 78 };

static void help_put(char *buf, size_t n, const char *s, int k) {
  size_t len = strlen(buf);
  for (; k > 0 && len + 1 < n; k--, s++) buf[len++] = *s == '\001' ? ' ' : *s;
  buf[len] = '\0';
}

static void help_break(char *buf, size_t n, int indent) {
  size_t len = strlen(buf);
  if (len < n) snprintf(buf + len, n - len, "\n%*s", indent, "");
}

/* Append text to buf, wrapped at HELP_WIDTH. col is the column the text
   starts at; continuation lines start at indent. A '\n' in the text breaks
   the line, and the next line keeps its own leading spaces on top of the
   indent. A '\001' is a space that does not break. */
static void help_wrap(char *buf, size_t n, const char *text, int col, int indent) {
  bool first = true;
  for (;;) {
    const char *nl = strchr(text, '\n'), *w;
    const char *end = nl ? nl : text + strlen(text);
    int lead = 0, cont;
    bool placed = first && col > indent;
    while (text + lead < end && text[lead] == ' ') lead++;
    if (!first) {
      help_break(buf, n, indent + lead);
      col = indent + lead;
    }
    cont = indent + lead;
    for (w = text + lead; w < end;) {
      int k = (int)strcspn(w, " \n");
      if (placed && col + 1 + k > HELP_WIDTH) {
        help_break(buf, n, cont);
        col = cont;
        placed = false;
      }
      if (placed) {
        help_put(buf, n, " ", 1);
        col++;
      }
      help_put(buf, n, w, k);
      col += k;
      placed = true;
      w += k;
      while (w < end && *w == ' ') w++;
    }
    if (!nl) break;
    text = nl + 1;
    first = false;
  }
}

/* One command's entry of `help`: name and arguments, the description, the
   XPPAUT keys, and the longer text. */
static void help_entry(App *a, const CommandInfo *c) {
  char buf[2048], head[160], text[512];
  int col;
  snprintf(head, sizeof head, "  %s%s%s", c->name, c->args ? " " : "", c->args ? c->args : "");
  col = (int)strlen(head);
  if (col < HELP_INDENT - 1) snprintf(buf, sizeof buf, "%-*s", HELP_INDENT, head);
  else snprintf(buf, sizeof buf, "%s\n%*s", head, HELP_INDENT, "");
  snprintf(text, sizeof text, "%s", c->description);
  if (c->shortcut) {
    size_t len = strlen(text);
    char keys[32];
    int i;
    snprintf(keys, sizeof keys, "%s", c->shortcut);
    for (i = 0; keys[i]; i++)
      if (keys[i] == ' ') keys[i] = '\001';
    snprintf(text + len, sizeof text - len, " [%s]", keys);
  }
  help_wrap(buf, sizeof buf, text, HELP_INDENT, HELP_INDENT);
  if (c->detail) {
    help_break(buf, sizeof buf, HELP_INDENT);
    help_wrap(buf, sizeof buf, c->detail, HELP_INDENT, HELP_INDENT);
  }
  app_log(a, "%s", buf);
}

/* The rows whose name is `topic` or starts with it and a space; how many. */
static int help_commands(App *a, const char *topic) {
  size_t n = strlen(topic);
  int i, found = 0;
  for (i = 0; i < app_ncommands; i++) {
    const char *c = app_command_table[i].name;
    if (SDL_strncasecmp(c, topic, n) == 0 && (c[n] == '\0' || c[n] == ' ')) {
      help_entry(a, &app_command_table[i]);
      found++;
    }
  }
  return found;
}

/* Is topic a command, or the first word of some ("auto", "ic")? */
static int help_commands_exist(const char *topic) {
  size_t n = strlen(topic);
  int i;
  for (i = 0; i < app_ncommands; i++) {
    const char *c = app_command_table[i].name;
    if (SDL_strncasecmp(c, topic, n) == 0 && (c[n] == '\0' || c[n] == ' ')) return 1;
  }
  return 0;
}

/* Other names that app_command() takes for a command of the table. */
static const struct {
  const char *alias, *command;
} help_aliases[] = {
    {"?", "help"},        {"go", "run"},         {"ig", "run"},
    {"cc", "continue"},   {"who", "whos"},       {"list", "whos"},
    {"equilibrium", "eq"}, {"sg", "eq"},         {"nn", "nullclines"},
    {"dd", "dirfield"},   {"e", "erase"},        {"wf", "fit"},
    {"psd", "spectrum"},  {"fft", "fourier"},    {"linearise", "linearize"},
    {"closed", "closedloop"}, {"ks", "kinescope"}, {"sweep", "range"},
    {"clc", "clear"},     {"exit", "quit"},      {"fq", "quit"},
    {"fig", "figure"},
};

/* Log a line of text wrapped at HELP_WIDTH, its continuation indented. */
static void help_say(App *a, const char *text) {
  char buf[2048];
  buf[0] = '\0';
  help_wrap(buf, sizeof buf, text, 0, 4);
  app_log(a, "%s", buf);
}

/* `help`: every command; `help COMMAND`: its entry; `help PAGE`: a manual
   page. A word that is both opens the page and prints the entries. */
static const doc_page *doc_page_of(const char *name);

static void cmd_help(App *a, char *rest) {
  char pages[512], line[1024], *topic = skip_space(rest), *end;
  const doc_page *p;
  int i, found;
  for (end = topic + strlen(topic); end > topic && isspace((unsigned char)end[-1]);) *--end = '\0';
  docs_names(pages, sizeof pages, true);
  if (!*topic) {
    help_say(a, "Commands (XPPAUT keyboard equivalents in brackets; help COMMAND "
                "for one command, help PAGE for a manual page):");
    for (i = 0; i < app_ncommands; i++) help_entry(a, &app_command_table[i]);
    snprintf(line, sizeof line, "Manual pages (help NAME opens one): %s", pages);
    help_say(a, line);
    return;
  }
  /* help opens a chapter of the manual; a command's reference page is doc's */
  p = strchr(topic, ' ') ? NULL : docs_find(topic);
  if (!docs_is_chapter(p)) p = NULL;
  if (p) ui_show_help(a, p->name);
  found = help_commands(a, topic);
  if (found && doc_page_of(topic)) {
    snprintf(line, sizeof line, "doc %s opens its reference page, with worked examples.", topic);
    help_say(a, line);
  }
  if (!found && !p) {
    for (i = 0; i < (int)(sizeof help_aliases / sizeof help_aliases[0]); i++)
      if (SDL_strcasecmp(help_aliases[i].alias, topic) == 0) {
        snprintf(line, sizeof line, "%s is another name for %s.", help_aliases[i].alias,
                 help_aliases[i].command);
        help_say(a, line);
        found = help_commands(a, help_aliases[i].command);
        break;
      }
  }
  if (!found && !p) {
    snprintf(line, sizeof line, "error: no command or manual page '%s'. Pages: %s. "
                                "'help' lists the commands.", topic, pages);
    help_say(a, line);
  }
}

static char *skip_space(char *s) {
  while (*s && isspace((unsigned char)*s)) s++;
  return s;
}

/* ---- doc: the reference page of a command or action --------------------- */

/* The reference page of a name: "auto steady" is the page auto-steady. */
static const doc_page *doc_page_of(const char *name) {
  char page[64];
  const doc_page *p;
  size_t i, k = 0;
  /* lower case, and one dash for each run of spaces */
  for (i = 0; name[i] && k + 1 < sizeof page; i++) {
    if (isspace((unsigned char)name[i])) {
      if (k && page[k - 1] != '-') page[k++] = '-';
    } else {
      page[k++] = (char)tolower((unsigned char)name[i]);
    }
  }
  page[k] = '\0';
  p = docs_find(page);
  return p && !strcmp(p->dir, "reference") ? p : NULL;
}

/* The edit distance between two names, for the closest matches. */
static int doc_distance(const char *a, const char *b) {
  int row[64], i, j, la = (int)strlen(a), lb = (int)strlen(b);
  if (la > 62 || lb > 62) return 99;
  for (j = 0; j <= lb; j++) row[j] = j;
  for (i = 1; i <= la; i++) {
    int diag = row[0];
    row[0] = i;
    for (j = 1; j <= lb; j++) {
      int up = row[j], best = diag + (tolower((unsigned char)a[i - 1]) != tolower((unsigned char)b[j - 1]));
      if (up + 1 < best) best = up + 1;
      if (row[j - 1] + 1 < best) best = row[j - 1] + 1;
      diag = up;
      row[j] = best;
    }
  }
  return row[lb];
}

/* Add a name to the list of closest matches if it contains the topic or is
   within a couple of letters of it. */
static void doc_candidate(char *list, size_t len, const char *name, const char *topic, int *n) {
  size_t used = strlen(list);
  int d = doc_distance(name, topic);
  if (*n >= 6 || used + strlen(name) + 4 > len) return;
  if (!SDL_strcasestr(name, topic) && d > 2 && d > (int)strlen(topic) / 3) return;
  snprintf(list + used, len - used, "%s%s", *n ? ", " : "", name);
  (*n)++;
}

/* `doc`: the reference index; `doc NAME`: the reference page of a command or
   action (another name of a command opens that command's page), else the
   manual page of that name, else the closest matches. */
static void cmd_doc(App *a, char *rest) {
  char line[1024], near[512], *topic = skip_space(rest), *end;
  const char *name;
  const doc_page *p;
  int i, n = 0;
  for (end = topic + strlen(topic); end > topic && isspace((unsigned char)end[-1]);) *--end = '\0';
  if (!*topic) {
    ui_show_help(a, "reference");
    return;
  }
  name = topic;
  for (i = 0; i < (int)(sizeof help_aliases / sizeof help_aliases[0]); i++)
    if (SDL_strcasecmp(help_aliases[i].alias, topic) == 0) name = help_aliases[i].command;
  p = doc_page_of(name);
  if (!p && !strchr(topic, ' ')) p = docs_find(topic); /* a chapter of the manual */
  if (p) {
    if (name != topic) {
      snprintf(line, sizeof line, "%s is another name for %s.", topic, name);
      help_say(a, line);
    }
    ui_show_help(a, p->name);
    return;
  }
  for (i = 0; i < app_ncommands; i++)
    if (SDL_strcasecmp(app_command_table[i].name, name) == 0) break;
  if (i < app_ncommands || help_commands_exist(name)) {
    snprintf(line, sizeof line, "%s has no reference page yet; its summary:", name);
    help_say(a, line);
    help_commands(a, name);
    return;
  }
  near[0] = '\0';
  for (p = doc_pages; p->name; p++)
    if (!strcmp(p->dir, "reference") && strcmp(p->name, "reference")) {
      char spaced[64];
      size_t k;
      snprintf(spaced, sizeof spaced, "%s", p->name);
      for (k = 0; spaced[k]; k++)
        if (spaced[k] == '-') spaced[k] = ' ';
      doc_candidate(near, sizeof near, spaced, topic, &n);
    }
  for (i = 0; i < app_ncommands; i++)
    if (!doc_page_of(app_command_table[i].name))
      doc_candidate(near, sizeof near, app_command_table[i].name, topic, &n);
  if (n)
    snprintf(line, sizeof line, "error: no reference page '%s'. Closest: %s. "
                                "'doc' alone opens the index.", topic, near);
  else
    snprintf(line, sizeof line, "error: no reference page '%s'. 'doc' alone opens "
                                "the index, and 'help' lists the commands.", topic);
  help_say(a, line);
}

static char *next_word(char **s) {
  char *w = skip_space(*s), *e;
  if (!*w) return NULL;
  e = w;
  while (*e && !isspace((unsigned char)*e)) e++;
  if (*e) *e++ = '\0';
  *s = e;
  return w;
}

static int col_index(App *a, const char *name) {
  int j;
  for (j = 0; j < a->ncols; j++)
    if (SDL_strcasecmp(a->cols[j], name) == 0) return j;
  app_log(a, "error: no column '%s'; type 'whos' for the names", name);
  return -1;
}

static bool is_number(const char *s) {
  char *end;
  if (!s) return false;
  strtod(s, &end);
  return end != s && *end == '\0';
}

static bool range_count(App *a, const char *word, int *out) {
  double n = strtod(word, NULL);
  if (!isfinite(n) || n < 2 || n > INT_MAX || n != floor(n)) {
    app_log(a, "error: range steps must be whole numbers of at least two.");
    return false;
  }
  *out = (int)n;
  return true;
}

/* time, phase, auto or auto2: a figure; -1 for any other word. */
static int figure_word(const char *w) {
  static const char *names[] = {"time", "phase", "auto", "auto2"};
  int i;
  for (i = 0; w && i < FIG_COUNT; i++)
    if (!strcmp(w, names[i])) return i;
  return -1;
}

/* kinescope capture [FIGURE] | clear | play [MS] | stop | show K |
   save FILE.gif [MS] | frames BASE | film [FIGURE]: XPPAUT's Kinescope. */
static void cmd_kinescope(App *a, char *rest) {
  Kinescope *k = &a->ks;
  char *w = next_word(&rest), *x = next_word(&rest);
  int f = figure_word(x);
  if (a->batch) {
    app_log(a, "error: the Kinescope takes pictures of the window: it needs the "
               "desktop app");
    return;
  }
  if (w && !strcmp(w, "capture")) {
    app_kine_capture(a, f >= 0 ? f : k->source);
  } else if (w && (!strcmp(w, "clear") || !strcmp(w, "reset"))) {
    app_kine_clear(a);
    app_log(a, "Kinescope emptied.");
  } else if (w && !strcmp(w, "play")) {
    if (x && (!is_number(x) || atoi(x) < 1)) {
      app_log(a, "error: kinescope play takes the milliseconds per frame, a "
                 "positive whole number (kinescope play 200)");
    } else if (k->n < 2) {
      app_log(a, "error: the Kinescope has %d frame%s; it plays two or more "
                 "(kinescope capture takes one)", k->n, k->n == 1 ? "" : "s");
    } else {
      if (x) k->ms = atoi(x);
      k->playing = true;
      k->acc = 0;
    }
  } else if (w && !strcmp(w, "stop")) {
    k->playing = false;
  } else if (w && !strcmp(w, "show") && x && is_number(x)) {
    int i = atoi(x);
    if (i >= 1 && i <= k->n) {
      k->cur = i - 1;
      k->playing = false;
    } else if (k->n == 0) {
      app_log(a, "error: the Kinescope has no frames yet.");
    } else {
      app_log(a, "error: the Kinescope has %d frame%s; show takes 1 to %d", k->n,
              k->n == 1 ? "" : "s", k->n);
    }
  } else if (w && !strcmp(w, "save") && x) {
    char *ms = next_word(&rest);
    app_kine_save_gif(a, x, ms && is_number(ms) ? atoi(ms) : k->ms);
  } else if (w && !strcmp(w, "frames") && x) {
    app_kine_save_frames(a, x);
  } else if (w && !strcmp(w, "film")) {
    app_film_range(a, f >= 0 ? f : k->source);
  } else if (w) {
    app_log(a, "Write: kinescope capture [time|phase|auto|auto2], clear, play "
               "[MS], stop, show K, save FILE.gif [MS], frames BASE, or film "
               "[FIGURE] (the Range tab's runs)");
  }
  a->show_kine = true;
}

/* spectrum, fourier, power, hist, hist2d, xcorr, mean, prc, hfun, fitdata,
   ensemble, linearize */
static int name_index(char (*names)[APP_NAME_LEN], int n, const char *name) {
  int i;
  for (i = 0; i < n; i++)
    if (SDL_strcasecmp(names[i], name) == 0) return i;
  return -1;
}

/* locus gain FROM TO [STEPS]             the gain K from pole placement
   locus feedback INPUT STATE FROM TO [STEPS]
   locus par NAME FROM TO [STEPS]         a parameter, the equilibrium followed */
static void cmd_locus(App *a, char *rest) {
  const LinearSystem *L = &a->an.lin;
  RootLocusUI *R = &a->an.locus;
  char *kind = next_word(&rest), *w;
  int input = -1, state = -1, par = -1, steps = 0;
  double lo, hi;
  if (!a->model_ok) {
    app_log(a, "error: open a model first");
    return;
  }
  if (kind && !strcmp(kind, "feedback")) {
    char *u = next_word(&rest), *v = next_word(&rest);
    if (u && L->inputs) input = name_index(L->inputs, L->m, u);
    if (v) state = name_index(a->vars, a->nvars, v);
    if (input < 0 || state < 0) {
      app_log(a, "error: write locus feedback INPUT STATE FROM TO, an input of "
                 "the linearisation and a state");
      return;
    }
  } else if (kind && (!strcmp(kind, "par") || !strcmp(kind, "parameter"))) {
    char *p = next_word(&rest);
    if (!p || (par = name_index(a->pars, a->npars, p)) < 0) {
      app_log(a, "error: write locus par NAME FROM TO with a parameter's name");
      return;
    }
  } else if (!kind || strcmp(kind, "gain") != 0) {
    app_log(a, "Write: locus gain FROM TO [STEPS] (the gain from poles), "
               "locus feedback INPUT STATE FROM TO [STEPS], or locus par NAME "
               "FROM TO [STEPS]");
    return;
  }
  if (!(w = next_word(&rest)) || !is_number(w)) {
    app_log(a, "error: give the range, FROM TO");
    return;
  }
  lo = atof(w);
  if (!(w = next_word(&rest)) || !is_number(w)) {
    app_log(a, "error: give the range, FROM TO");
    return;
  }
  hi = atof(w);
  if ((w = next_word(&rest)) && is_number(w)) steps = atoi(w);
  a->show_analysis = true;
  if (par >= 0) {
    R->mode = 2;
    R->par = par;
    R->p_lo = lo;
    R->p_hi = hi;
    R->p_steps = steps ? steps : 101;
    app_parameter_locus(a, par, lo, hi, R->p_steps);
  } else {
    R->mode = input >= 0 ? 1 : 0;
    if (input >= 0) {
      R->input = input;
      R->state = state;
    }
    R->g_lo = lo;
    R->g_hi = hi;
    R->g_steps = steps ? steps : 201;
    app_gain_locus(a, R->mode, input, state, lo, hi, R->g_steps);
  }
  R->form_set = true;
}

static void cmd_analysis(App *a, const char *cmd, char *rest) {
  AnalysisUI *n = &a->an;
  char *w = NULL;
  if (!a->model_ok) {
    app_log(a, "error: open a model first");
    return;
  }
  if (!strcmp(cmd, "lyap_spectrum")) {
    double opts[] = {100, 20, 1, 1e-9};
    int i = 0;
    while ((w = next_word(&rest))) {
      if (i == 4 || !is_number(w)) {
        app_log(a, "error: write lyap_spectrum [DURATION [TRANSIENT [INTERVAL [TOLERANCE]]]]");
        return;
      }
      opts[i++] = strtod(w, NULL);
    }
    n->tool = AN_LYAPUNOV_SPECTRUM;
    n->lyap_duration = opts[0];
    n->lyap_transient = opts[1];
    n->lyap_interval = opts[2];
    n->lyap_tolerance = opts[3];
  } else if (!strcmp(cmd, "ensemble")) {
    n->tool = AN_ENSEMBLE;
    if ((w = next_word(&rest)) && is_number(w)) n->trials = atoi(w);
  } else if (!strcmp(cmd, "linearize") || !strcmp(cmd, "linearise")) {
    /* linearize [at eq|ic] [inputs] [P1 P2 ...] */
    char list[512];
    size_t k = 0;
    list[0] = '\0';
    n->tool = AN_LINEARIZE;
    n->lin_at = 0;
    while ((w = next_word(&rest))) {
      if (!strcmp(w, "at")) {
        char *where = next_word(&rest);
        if (where && (!strcmp(where, "eq") || !strcmp(where, "equilibrium")))
          n->lin_at = 0;
        else if (where && (!strcmp(where, "ic") || !strcmp(where, "initial")))
          n->lin_at = 1;
        else {
          app_log(a, "Write: linearize [at eq | at ic] [inputs] P1 P2 ..., "
                     "e.g. linearize at eq inputs iapp");
          return;
        }
      } else if (strcmp(w, "inputs") != 0 && k < sizeof list - 1) {
        k += (size_t)snprintf(list + k, sizeof list - k, "%s%s", k ? ", " : "", w);
      }
    }
    snprintf(n->lin_inputs, sizeof n->lin_inputs, "%s", list);
  } else if (!strcmp(cmd, "prc")) {
    n->tool = AN_PRC;
    w = next_word(&rest);
    if (w && !strcmp(w, "stored")) {
      if (next_word(&rest))
        app_log(a, "error: prc stored takes no further arguments");
      else
        app_stored_adjoint(a);
      return;
    }
    if (is_number(w)) n->transient = atof(w);
  } else if (!strcmp(cmd, "hfun")) {
    int i = 0;
    char *f;
    n->tool = AN_HFUNCTION;
    for (f = strtok(rest, ";"); f && i < a->nvars; f = strtok(NULL, ";"), i++)
      snprintf(n->coupling[i], sizeof n->coupling[i], "%s", skip_space(f));
    if (i > 0 && i < a->nvars)
      app_log(a, "note: %d of %d coupling formulas given; the rest are kept",
              i, a->nvars);
  } else if (!strcmp(cmd, "fitdata")) {
    char *file = next_word(&rest), *vars = next_word(&rest),
         *cols = next_word(&rest), *pars = next_word(&rest);
    if (!pars) {
      app_log(a, "Write: fitdata FILE VARS COLS PARS, e.g. fitdata v.dat V 2 "
                 "gca,gk");
      return;
    }
    n->tool = AN_FIT;
    snprintf(n->fit_file, sizeof n->fit_file, "%s", file);
    snprintf(n->fit_vars, sizeof n->fit_vars, "%s", vars);
    snprintf(n->fit_cols, sizeof n->fit_cols, "%s", cols);
    snprintf(n->fit_pars, sizeof n->fit_pars, "%s", pars);
  } else {
    int c;
    if (!(w = next_word(&rest))) {
      app_log(a, "error: give a column, e.g. %s V", cmd);
      return;
    }
    if ((c = col_index(a, w)) < 0) return;
    n->col = c;
    n->col2 = c;
    if (!strcmp(cmd, "spectrum") || !strcmp(cmd, "psd")) {
      n->tool = AN_SPECTRUM;
      n->spec_kind = 0;
      while ((w = next_word(&rest))) {
        if (!strcmp(w, "psd")) n->spec_kind = 0;
        else if (!strcmp(w, "cross")) n->spec_kind = 1;
        else if (!strcmp(w, "coherence")) n->spec_kind = 2;
        else if (is_number(w)) n->spec_len = atoi(w);
        else if ((c = col_index(a, w)) >= 0) {
          n->col2 = c;
          if (n->spec_kind == 0) n->spec_kind = 1;
        } else
          return;
      }
    } else if (!strcmp(cmd, "fourier") || !strcmp(cmd, "fft") ||
               !strcmp(cmd, "power")) {
      n->tool = AN_FOURIER;
      n->polar = !strcmp(cmd, "power");
    } else if (!strcmp(cmd, "hist")) {
      char *lo, *hi;
      n->tool = AN_HISTOGRAM;
      if ((w = next_word(&rest))) n->bins = atoi(w);
      lo = next_word(&rest);
      hi = next_word(&rest);
      n->auto_range = !(lo && hi);
      if (lo && hi) {
        n->lo = atof(lo);
        n->hi = atof(hi);
      }
    } else if (!strcmp(cmd, "hist2d")) {
      n->tool = AN_HISTOGRAM2D;
      if (!(w = next_word(&rest)) || (c = col_index(a, w)) < 0) {
        app_log(a, "error: write hist2d X Y [BINS]");
        return;
      }
      n->col2 = c;
      if ((w = next_word(&rest))) n->bins = n->bins2 = atoi(w);
      n->auto_range = true;
    } else if (!strcmp(cmd, "xcorr")) {
      n->tool = AN_CORRELATION;
      while ((w = next_word(&rest))) {
        if (is_number(w)) n->lags = atoi(w);
        else if ((c = col_index(a, w)) >= 0) n->col2 = c;
        else return;
      }
    } else {
      n->tool = AN_STATISTICS;
    }
  }
  a->show_analysis = true;
  snprintf(a->focus, sizeof a->focus, "analysis");
  app_analysis_run(a);
}

static void cmd_phase_model(App *a, char *rest) {
  char **formulas;
  char *formula;
  int i = 0;
  if (!a->model_ok) return;
  formulas = malloc((size_t)a->nvars * sizeof(*formulas));
  if (!formulas) {
    app_log(a, "error: not enough memory for the coupling formulas");
    return;
  }
  for (formula = strtok(rest, ";"); formula && i < a->nvars;
       formula = strtok(NULL, ";")) {
    formula = skip_space(formula);
    if (!*formula || strlen(formula) >= sizeof(a->an.coupling[0])) break;
    formulas[i++] = formula;
  }
  if (formula || i != a->nvars) {
    app_log(a, "error: phase_model needs %d semicolon-separated coupling formulas",
            a->nvars);
    free(formulas);
    return;
  }
  for (i = 0; i < a->nvars; i++)
    snprintf(a->an.coupling[i], sizeof(a->an.coupling[i]), "%s", formulas[i]);
  free(formulas);
  a->an.tool = AN_PHASE_REDUCTION;
  a->show_analysis = true;
  snprintf(a->focus, sizeof a->focus, "analysis");
  app_analysis_run(a);
}

static void cmd_cycle(App *a, const char *cmd, char *rest) {
  const bool phase = !strcmp(cmd, "phase");
  const int limit = phase ? 4 : 2;
  double args[4] = {phase ? 0 : 12, phase ? 0 : 1, 0.02, 100};
  int n = 0;
  char *w;
  if (!a->model_ok) {
    app_log(a, "error: open a model first");
    return;
  }
  while ((w = next_word(&rest))) {
    if (n == limit || !is_number(w) || !isfinite(args[n] = strtod(w, NULL)))
      break;
    n++;
  }
  if (w || (phase && (n < 2 || args[2] <= 0 || args[3] <= 0)) ||
      (!phase && (args[0] < 1 || args[0] > INT_MAX ||
                  args[0] != floor(args[0]) || args[1] <= 0))) {
    app_log(a, "%s", phase
           ? "error: write phase X Y [DELTA [TMAX]] with finite coordinates and positive limits"
           : "error: write isochrons [COUNT [LENGTH]] with a positive whole count and length");
    return;
  }
  if (phase)
    app_asymptotic_phase(a, args, args[2], args[3]);
  else
    app_isochrons(a, (int)args[0], args[1]);
}

static void cmd_phase_compare(App *a, char *rest) {
  AnalysisUI *n = &a->an;
  char *strength = next_word(&rest), *detuning = next_word(&rest), *lag = next_word(&rest);
  char *amp1 = next_word(&rest), *amp2 = next_word(&rest), *file = skip_space(rest);
  if (!is_number(strength) || !is_number(detuning) || !lag || !amp1 || !amp2 || !*file ||
      strlen(lag) >= sizeof n->sync_lag || strlen(amp1) >= sizeof n->sync_amp1 ||
      strlen(amp2) >= sizeof n->sync_amp2 || strlen(file) >= sizeof n->sync_path) {
    app_log(a, "error: write phase_compare STRENGTH DETUNING LAG A1 A2 FILE.ode");
    return;
  }
  n->sync_strength = strtod(strength, NULL);
  n->sync_detuning = strtod(detuning, NULL);
  snprintf(n->sync_lag, sizeof n->sync_lag, "%s", lag);
  snprintf(n->sync_amp1, sizeof n->sync_amp1, "%s", strcmp(amp1, "-") ? amp1 : "");
  snprintf(n->sync_amp2, sizeof n->sync_amp2, "%s", strcmp(amp2, "-") ? amp2 : "");
  snprintf(n->sync_path, sizeof n->sync_path, "%s", file);
  n->tool = AN_PHASE_COMPARISON;
  a->show_analysis = true;
  snprintf(a->focus, sizeof a->focus, "analysis");
  app_analysis_run(a);
}

static void cmd_phase_locks(App *a, char *rest) {
  char *strength = next_word(&rest), *detuning = next_word(&rest);
  double k, difference;
  if (!a->model_ok) {
    app_log(a, "error: open a model first");
    return;
  }
  if (!is_number(strength) || !is_number(detuning) || next_word(&rest) ||
      !isfinite(k = strtod(strength, NULL)) || !isfinite(difference = strtod(detuning, NULL))) {
    app_log(a, "error: write phase_locks STRENGTH DETUNING with two finite numbers");
    return;
  }
  a->an.sync_strength = k;
  a->an.sync_detuning = difference;
  a->an.tool = AN_PHASE_LOCKS;
  a->show_analysis = true;
  snprintf(a->focus, sizeof a->focus, "analysis");
  app_analysis_run(a);
}

/* A parameter's or a variable's value: the whole text must be a number.
   atof() read "abc" as 0 and "2*0.05" as 2, so a typo set a wrong value
   without a word. */
static bool set_number(App *a, const char *name, const char *text, double *v) {
  char *end;
  *v = strtod(text, &end);
  while (*end && isspace((unsigned char)*end)) end++;
  if (end == text || *end || !isfinite(*v)) {
    app_log(a, "error: %s=%s: the value must be a number (write 0.1, 1e-3, -2; "
               "not a formula)", name, text);
    return false;
  }
  return true;
}

static void cmd_set(App *a, char *rest) {
  rest = skip_space(rest);
  if (!SDL_strncasecmp(rest, "slider", 6) && isspace((unsigned char)rest[6])) {
    char *args = rest + 6;
    char *name = next_word(&args), *low = next_word(&args), *high = next_word(&args);
    int i = name ? app_find_par(a, name) : -1;
    double lo, hi;
    if (i < 0 || next_word(&args) || (low && !high && SDL_strcasecmp(low, "auto"))) {
      app_log(a, "error: use set slider PARAM [MIN MAX | auto]");
      return;
    }
    if (low && high) {
      if (!set_number(a, "minimum", low, &lo) || !set_number(a, "maximum", high, &hi)) return;
      if (!app_set_slider_range(a, i, lo, hi, false)) {
        app_log(a, "error: slider bounds must be finite and increasing within the slider's range");
        return;
      }
    } else if (low) {
      app_set_slider_range(a, i, 0, 0, true);
    }
    app_log(a, "Slider %s: %.17g to %.17g (%s), value %.17g", a->pars[i],
            a->par[i].lo, a->par[i].hi, a->par[i].custom ? "custom" : "automatic", a->par[i].value);
    return;
  }
  bool qualified = !SDL_strncasecmp(rest, "option", 6) && isspace((unsigned char)rest[6]);
  if (qualified) rest = skip_space(rest + 6);
  char *tok = strtok(rest, " ,;");
  while (tok) {
    char *eq = strchr(tok, '=');
    if (!eq) {
      app_log(a, "error: write set NAME=VALUE (got '%s')", tok);
    } else {
      int i;
      double v;
      *eq = '\0';
      if (qualified) {
        app_set_solver_option(a, tok, eq + 1, true);
      } else if ((i = app_find_par(a, tok)) >= 0) {
        if (set_number(a, tok, eq + 1, &v)) app_set_param(a, i, v);
      } else if ((i = app_find_var(a, tok)) >= 0) {
        if (set_number(a, tok, eq + 1, &v)) app_set_ic(a, i, v);
      } else {
        /* an option; a name that is no option either is refused by the
           engine, which logs "error: unknown name NAME" */
        app_set_option(a, tok, eq + 1);
      }
    }
    tok = strtok(NULL, " ,;");
  }
}

static void cmd_whos(App *a) {
  int i;
  char line[4096];
  int k = 0;
  if (!a->model_ok) {
    app_log(a, "No model loaded.");
    return;
  }
  k = snprintf(line, sizeof line, "Variables (initial value):");
  for (i = 0; i < a->nvars && k < (int)sizeof line - 64; i++)
    k += snprintf(line + k, sizeof line - k, " %s=%g", a->vars[i], a->ic[i]);
  app_log(a, "%s", line);
  k = snprintf(line, sizeof line, "Parameters:");
  for (i = 0; i < a->npars && k < (int)sizeof line - 64; i++)
    k += snprintf(line + k, sizeof line - k, " %s=%g", a->pars[i],
                  a->par[i].value);
  app_log(a, "%s", line);
  app_log(a, "Output columns: %d. Method %s, total %g, dt %g.", a->ncols,
          app_method_name(a->meth), a->total, a->dt);
}

static const char *action_key(App *a, int point, const char *word) {
  const xppe_auto_point_info *p = &a->au.info[point];
  if (p->two_parameter) {
    const char *family = a->au.diagnostics[point].restart;
    bool fixed = !strcmp(family, "fixed-period");
    if (family[0] &&
        (!strcmp(word, "resume") || !strcmp(word, "extend") ||
         (fixed && !strcmp(word, "fixed")) ||
         (!fixed && (!strcmp(word, "two") || !strcmp(word, "two-parameter")))))
      return "resume";
    return NULL;
  }
  /* From a fold XPPAUT's AUTO always follows the fold in two parameters
     (auto_run() in auto_nox.c), whatever else is asked. */
  if (strcmp(p->type_name, "LP") == 0)
    return !strcmp(word, "two") || !strcmp(word, "two-parameter") ? "" : NULL;
  if (!strcmp(word, "periodic")) return "p";
  if (!strcmp(word, "two") || !strcmp(word, "two-parameter"))
    return strcmp(p->type_name, "LP") == 0 ? "" : "t";
  if (!strcmp(word, "extend")) return (p->periodic || !strcmp(p->type_name, "HB") ||
                                       !strcmp(p->type_name, "BP") ||
                                       !strcmp(p->type_name, "PD") ||
                                       !strcmp(p->type_name, "TR"))
                                          ? "e"
                                          : "";
  if (!strcmp(word, "switch")) return "s";
  if (!strcmp(word, "doubling")) return "d";
  if (!strcmp(word, "fixed")) return "f";
  return NULL;
}

/* The show_ flag of a window named as in 'show NAME'. */
#define WINDOW_NAMES                                                              \
  "time, phase, auto, editor, data, help, console, workspace, models, array, "   \
  "analysis, 3d, animator, diagnostics, study, range"

static bool *window_flag(App *a, const char *w) {
  static const char *names[] = {"time",      "phase",   "auto",   "editor",   "data",
                                "help",      "console", "workspace", "models", "array",
                                "analysis",  "3d",      "animator", "diagnostics", "study", "range"};
  bool *flags[] = {&a->show_time,     &a->show_phase,    &a->show_auto,
                   &a->show_editor,   &a->show_data,     &a->show_help,
                   &a->show_console,  &a->show_workspace, &a->show_browser,
                   &a->show_array,    &a->show_analysis, &a->show_view3d,
                   &a->show_ani,      &a->show_diagnostics, &a->show_study, &a->show_range};
  int i;
  for (i = 0; i < (int)(sizeof names / sizeof names[0]); i++)
    if (SDL_strncasecmp(w, names[i], strlen(w)) == 0) return flags[i];
  return NULL;
}

/* AUTO labels are positive integers. A missing label must never resolve
   to one of the many regular rows with label zero. */
static int auto_label_row(const App *a, const char *text) {
  if (!text || !*text) return -1;
  char *end;
  long label = strtol(text, &end, 10);
  if (*end || label < 1 || label > INT_MAX) return -1;
  for (int i = 0; i < a->au.count; ++i)
    if (a->au.info[i].label == label) return i;
  return -1;
}

static void cmd_auto(App *a, char *rest) {
  char *w = next_word(&rest);
  if (!a->model_ok) {
    app_log(a, "No model loaded.");
    return;
  }
  if (!w || !strcmp(w, "steady") || !strcmp(w, "eq") || !strcmp(w, "cycle")) {
    bool cycle = w && !strcmp(w, "cycle");
    char *par = next_word(&rest);
    if (par) {
      int i = app_find_par(a, par);
      if (i < 0) {
        app_log(a, "error: no parameter %s", par);
        return;
      }
      if (*skip_space(rest)) {
        app_log(a, "error: use auto %s PARAM with one parameter", cycle ? "cycle" : "steady");
        return;
      }
      if (i == a->au.second_par) a->au.second_par = a->au.main_par;
      a->au.main_par = i;
    }
    a->show_auto = true;
    if (cycle) app_auto_cycle(a);
    else app_auto_equilibria(a);
  } else if (!strcmp(w, "from")) {
    char *lab = next_word(&rest), *act = next_word(&rest), *second = next_word(&rest);
    int point = auto_label_row(a, lab);
    bool two = act && (!strcmp(act, "two") || !strcmp(act, "two-parameter") || !strcmp(act, "fixed"));
    int next_second = a->au.second_par;
    const char *key;
    if (*skip_space(rest) || (second && !two)) {
      app_log(a, "error: use auto from LABEL two or fixed for a second parameter");
      return;
    }
    if (second) {
      /* auto from LABEL two PAR2: the second parameter of the curve */
      int j = app_find_par(a, second);
      if (j < 0) {
        app_log(a, "error: no parameter %s", second);
        return;
      }
      next_second = j;
    }
    if (point < 0) {
      app_log(a, "error: no point labelled %s", lab ? lab : "?");
      return;
    }
    key = action_key(a, point, act ? act : "extend");
    if (!key && a->au.info[point].two_parameter) {
      if (!a->eng->api.xppe_auto_point_restart)
        app_log(a, "error: resuming a two-parameter curve requires engine API 35 or later.");
      else if (a->au.diagnostics[point].restart[0])
        app_log(a, "error: use auto from %d resume for this two-parameter curve.",
                a->au.info[point].label);
      else
        app_log(a, "error: choose a labelled regular point or endpoint on a supported curve.");
      return;
    }
    if (!key && strcmp(a->au.info[point].type_name, "LP") == 0) {
      app_log(a, "error: from a fold (LP) AUTO can only follow the fold in two "
                 "parameters: write auto from %d two", a->au.info[point].label);
      return;
    }
    if (!key) {
      app_log(a, "error: unknown action %s", act);
      return;
    }
    const xppe_auto_point_info *p = &a->au.info[point];
    const char *par = a->eng->api.xppe_auto_parameter_name(p->par1_slot);
    int main = par ? app_find_par(a, par) : -1;
    if (main < 0) {
      app_log(a, "error: the labelled point has no continuation parameter");
      return;
    }
    int old_main = a->au.main_par, old_second = a->au.second_par;
    if (p->two_parameter) {
      const char *par2 = a->eng->api.xppe_auto_parameter_name(p->par2_slot);
      int recorded = par2 ? app_find_par(a, par2) : -1;
      if (recorded < 0 || (second && next_second != recorded)) {
        app_log(a, "error: resume requires the recorded axes in their original order.");
        return;
      }
      next_second = recorded;
    }
    if (!second && next_second == main && old_main != main) next_second = old_main;
    if (two && (next_second < 0 || next_second == main)) {
      app_log(a, "error: two-parameter continuation needs two distinct parameters");
      return;
    }
    a->au.main_par = main;
    a->au.second_par = next_second;
    if (app_auto_continue(a, point, key))
      a->au.selected = point < a->au.count ? point : -1;
    else if (a->model_ok) {
      a->au.main_par = old_main;
      a->au.second_par = old_second;
    }
  } else if (!strcmp(w, "crossing")) {
    char *arg = next_word(&rest);
    if (!arg) {
      app_auto_list_crossings(a);
    } else {
      char *end;
      long row = strtol(arg, &end, 10);
      if (*end || row <= 0 || row > a->au.count || *skip_space(rest))
        app_log(a, "error: auto crossing needs one ending row from 1 to %d.", a->au.count);
      else app_auto_crossing(a, (int)row - 1);
    }
  } else if (!strcmp(w, "view")) {
    char *arg = next_word(&rest);
    if (!arg) {
      app_auto_list_views(a);
    } else {
      char *end, *option = next_word(&rest);
      long row = strtol(arg, &end, 10);
      if (*end || row <= 0 || row > a->au.count ||
          (option && (strcmp(option, "only") || *skip_space(rest))))
        app_log(a, "error: auto view ROW [only] needs a row from 1 to %d.", a->au.count);
      else {
        app_auto_view(a, (int)row - 1, option != NULL);
        a->au.focus_plane = a->au.info[row - 1].two_parameter ? 2 : 1;
        a->show_auto = true;
        snprintf(a->focus, sizeof a->focus, "auto");
      }
    }
  } else if (!strcmp(w, "reset")) {
    app_auto_reset(a);
  } else if (!strcmp(w, "save") || !strcmp(w, "load")) {
    char *p = skip_space(rest);
    if (!*p)
      app_log(a, "Write: auto %s FILE.auto", w);
    else if (w[0] == 's')
      app_auto_save(a, p);
    else
      app_auto_load(a, p);
  } else if (!strcmp(w, "orbit") || !strcmp(w, "prepare") ||
             !strcmp(w, "criticality") || !strcmp(w, "doublezero")) {
    char *lab = next_word(&rest);
    int point = auto_label_row(a, lab);
    if (strcmp(w, "prepare") && *skip_space(rest))
      app_log(a, "error: auto %s needs exactly one label", w);
    else if (point < 0)
      app_log(a, "error: no point labelled %s", lab ? lab : "?");
    else {
      a->au.selected = point;
      if (!strcmp(w, "orbit")) {
        app_auto_orbit(a, point);
      } else if (!strcmp(w, "criticality")) {
        app_auto_hopf_criticality(a, point);
      } else if (!strcmp(w, "doublezero")) {
        app_auto_double_zero(a, point);
      } else {
        char *count = next_word(&rest), *end;
        long intervals = count ? strtol(count, &end, 10) : 400;
        if ((count && *end) || intervals < 8 || intervals > 20000 || *skip_space(rest)) {
          app_log(a, "Write: auto prepare LABEL [INTERVALS from 8 to 20000]");
          return;
        }
        app_auto_prepare_cycle(a, point, (int)intervals);
      }
    }
  } else if (!strcmp(w, "set")) {
    app_auto_configure(a, rest);
  } else {
    app_log(a, "error: unknown auto command '%s'; try 'help'", w);
  }
}

/* many N [seed S] [VAR LO HI]... [keep COL LO HI]: N runs from random
   initial values (Workspace > Many runs). */
static void cmd_many(App *a, char *rest) {
  ManyUI *m = &a->mu;
  char *w = next_word(&rest);
  int i;
  if (!m->use || !w) {
    app_log(a, "Write: many N [seed S] VAR LO HI ... [keep COLUMN LO HI]");
    return;
  }
  m->n = atoi(w);
  for (i = 0; i < a->nvars; i++) m->use[i] = false;
  m->req_col = -1;
  while ((w = next_word(&rest)) != NULL) {
    if (!strcmp(w, "seed")) {
      char *s = next_word(&rest);
      if (s) m->seed = atoi(s);
    } else if (!strcmp(w, "keep")) {
      char *c = next_word(&rest), *lo = next_word(&rest), *hi = next_word(&rest);
      int j = c ? col_index(a, c) : -1;
      if (j <= 0 || !lo || !hi) {
        app_log(a, "error: keep COLUMN LO HI");
        return;
      }
      m->req_col = j;
      m->req_lo = strtod(lo, NULL);
      m->req_hi = strtod(hi, NULL);
    } else {
      char *lo = next_word(&rest), *hi = next_word(&rest);
      int v = app_find_var(a, w);
      if (v < 0 || !lo || !hi) {
        app_log(a, "error: %s is not a variable, or its LO HI are missing", w);
        return;
      }
      m->use[v] = true;
      m->lo[v] = strtod(lo, NULL);
      m->hi[v] = strtod(hi, NULL);
    }
  }
  app_many_runs(a);
}

/* shoot [eps E] [time T] [unstable|stable|both] */
static void cmd_shoot(App *a, char *rest) {
  ManyUI *m = &a->mu;
  char *w;
  m->dirs = 0;
  m->shoot_total = 0;
  while ((w = next_word(&rest)) != NULL) {
    if (!strcmp(w, "eps")) {
      char *v = next_word(&rest);
      if (!v || !is_number(v) || !isfinite(strtod(v, NULL)) || strtod(v, NULL) <= 0) {
        app_log(a, "error: shoot eps requires a finite positive number.");
        return;
      }
      m->eps = strtod(v, NULL);
    } else if (!strcmp(w, "time")) {
      char *v = next_word(&rest);
      if (!v || !is_number(v) || !isfinite(strtod(v, NULL)) || strtod(v, NULL) < 0) {
        app_log(a, "error: shoot time requires a finite nonnegative number.");
        return;
      }
      m->shoot_total = strtod(v, NULL);
    } else if (!strcmp(w, "stable")) {
      m->dirs = 1;
    } else if (!strcmp(w, "both") || !strcmp(w, "all")) {
      m->dirs = 2;
    } else if (strcmp(w, "unstable") != 0) {
      app_log(a, "error: shoot [eps E] [time T] [unstable|stable|both]");
      return;
    }
  }
  app_shoot(a);
}

/* annotate WHERE text X Y [size PT] [color #rrggbb] TEXT
   annotate WHERE arrow X1 Y1 X2 Y2 [color #rrggbb]
   annotate WHERE marker X Y [o|s|^|D|x|+|*|.] [color #rrggbb]
   annotate WHERE clear [K]: XPPAUT's Text, etc. menu. WHERE is time, phase,
   auto, auto2 or figure (the Figure window's selected panel). */
static void cmd_annotate(App *a, char *rest) {
  static const char *symbols[] = {"", "o", "s", "^", "D", "x", "+", "*", "."};
  char *where = next_word(&rest), *kind = next_word(&rest), *v[4] = {0};
  int w, i, need = 0;
  FigNote n;
  const char *usage = "annotate time|phase|auto|auto2|figure text X Y [size PT] [color #rrggbb] "
                      "TEXT | arrow X1 Y1 X2 Y2 | marker X Y [SYMBOL] | clear [K]";
  w = where && !strcmp(where, "figure") ? APP_NOTE_FIGURE : figure_word(where);
  if (w < 0 || !kind) {
    app_log(a, "error: %s", usage);
    return;
  }
  if (!strcmp(kind, "clear")) {
    char *k = next_word(&rest);
    if (k && (!is_number(k) || atoi(k) < 1)) {
      app_log(a, "error: annotate %s clear [K]: K is the annotation's number, from 1", where);
      return;
    }
    app_note_clear(a, w, k ? atoi(k) - 1 : -1);
    return;
  }
  memset(&n, 0, sizeof n);
  if (!strcmp(kind, "text")) n.kind = FIG_NOTE_TEXT, need = 2;
  else if (!strcmp(kind, "arrow")) n.kind = FIG_NOTE_ARROW, need = 4;
  else if (!strcmp(kind, "marker")) n.kind = FIG_NOTE_MARKER, need = 2;
  else {
    app_log(a, "error: %s", usage);
    return;
  }
  for (i = 0; i < need; i++) {
    v[i] = next_word(&rest);
    if (!is_number(v[i])) {
      app_log(a, "error: annotate %s: %d numbers (the position in the plot's own units)", kind,
              need);
      return;
    }
  }
  n.x = strtod(v[0], NULL);
  n.y = strtod(v[1], NULL);
  if (need == 4) {
    n.x2 = strtod(v[2], NULL);
    n.y2 = strtod(v[3], NULL);
  }
  n.marker = FIG_MARK_CIRCLE;
  for (;;) {
    char *p = skip_space(rest), *o;
    bool opt = (!strncmp(p, "size", 4) && isspace((unsigned char)p[4])) ||
               (!strncmp(p, "color", 5) && isspace((unsigned char)p[5]));
    if (n.kind == FIG_NOTE_MARKER && !opt) {
      int m;
      for (m = 1; m < FIG_MARK_COUNT; m++)
        if (!strncmp(p, symbols[m], strlen(symbols[m])) &&
            (!p[strlen(symbols[m])] || isspace((unsigned char)p[strlen(symbols[m])]))) {
          n.marker = m;
          next_word(&rest);
          break;
        }
      if (m < FIG_MARK_COUNT) continue;
    }
    if (!opt) break;
    o = next_word(&rest);
    if (!strcmp(o, "size")) {
      char *s = next_word(&rest);
      if (!is_number(s) || !(strtod(s, NULL) > 0)) {
        app_log(a, "error: annotate: size is a positive number of points, not '%s'", s ? s : "");
        return;
      }
      n.pt = (float)atof(s);
    } else {
      char *c = next_word(&rest), *h = c && c[0] == '#' ? c + 1 : c;
      unsigned u;
      if (!h || strlen(h) != 6 || strspn(h, "0123456789abcdefABCDEF") != 6) {
        app_log(a, "error: annotate: color is #rrggbb (six hex digits), not '%s'", c ? c : "");
        return;
      }
      u = (unsigned)strtoul(h, NULL, 16);
      n.rgb[0] = ((u >> 16) & 255) / 255.0f;
      n.rgb[1] = ((u >> 8) & 255) / 255.0f;
      n.rgb[2] = (u & 255) / 255.0f;
    }
  }
  if (n.kind == FIG_NOTE_TEXT) snprintf(n.text, FIG_TEXT, "%s", skip_space(rest));
  app_note_add(a, w, &n);
}

/* A whole number from 1 (rows, columns, panels, dpi). */
static bool is_count(const char *s) {
  return is_number(s) && atof(s) >= 1 && atof(s) <= 100000 && atof(s) == (int)atof(s);
}

/* The words of figure style: each option checked before any is applied. */
static bool fig_style(App *a, FigSeries *s, char *rest) {
  static const char *lines[] = {"none", "-", "--", ":", "-."};
  static const char *marks[] = {"none", "o", "s", "^", "D", "x", "+", "*", "."};
  char *o;
  int i;
  while ((o = next_word(&rest)) != NULL) {
    if (!strcmp(o, "color")) {
      char *c = next_word(&rest), *h = c && c[0] == '#' ? c + 1 : c;
      unsigned v;
      if (!h || strlen(h) != 6 || strspn(h, "0123456789abcdefABCDEF") != 6) {
        app_log(a, "error: figure style: color is #rrggbb (six hex digits), not '%s'", c ? c : "");
        return false;
      }
      v = (unsigned)strtoul(h, NULL, 16);
      s->color[0] = ((v >> 16) & 255) / 255.0f;
      s->color[1] = ((v >> 8) & 255) / 255.0f;
      s->color[2] = (v & 255) / 255.0f;
      memcpy(s->mcolor, s->color, sizeof s->color);
    } else if (!strcmp(o, "line") || !strcmp(o, "marker")) {
      bool line = o[0] == 'l';
      const char **names = line ? lines : marks;
      int n = line ? FIG_LINE_COUNT : FIG_MARK_COUNT;
      char *l = next_word(&rest);
      for (i = 0; l && i < n; i++)
        if (!strcmp(l, names[i])) break;
      if (!l || i == n) {
        app_log(a, line ? "error: figure style: line is -, --, :, -. or none, not '%s'"
                        : "error: figure style: marker is o, s, ^, D, x, +, *, . or none, "
                          "not '%s'", l ? l : "");
        return false;
      }
      if (line) s->line = i;
      else s->marker = i;
    } else if (!strcmp(o, "width")) {
      char *v = next_word(&rest);
      if (!is_number(v) || atof(v) <= 0) {
        app_log(a, "error: figure style: width is a positive number of points");
        return false;
      }
      s->width = (float)atof(v);
    } else if (!strcmp(o, "scale")) {
      char *sx = next_word(&rest), *sy = next_word(&rest);
      if (!is_number(sx) || !is_number(sy)) {
        app_log(a, "error: figure style: scale SX SY, two numbers");
        return false;
      }
      s->sx = strtod(sx, NULL);
      s->sy = strtod(sy, NULL);
    } else if (!strcmp(o, "label")) {
      snprintf(s->label, FIG_TEXT, "%s", skip_space(rest));
      break;
    } else {
      app_log(a, "error: figure style takes color, line, width, marker, scale and "
                 "label, not '%s'", o);
      return false;
    }
  }
  return true;
}

/* figure ...: the Figure window from the command window and scripts. */
static void cmd_figure(App *a, char *rest) {
  FigUI *g = &a->fg;
  char *w = next_word(&rest);
  int panel = g->panel;
  if (!w) {
    a->show_figure = true;
    snprintf(a->focus, sizeof a->focus, "figure");
    return;
  }
  if (!strcmp(w, "new")) {
    char *ws = next_word(&rest), *hs = next_word(&rest), *rs = next_word(&rest),
         *cs = next_word(&rest);
    if ((ws && (!is_number(ws) || atof(ws) <= 5)) || (hs && (!is_number(hs) || atof(hs) <= 5)) ||
        (rs && !is_count(rs)) || (cs && !is_count(cs)) ||
        (rs ? atoi(rs) : 1) * (cs ? atoi(cs) : 1) > FIG_MAX_PANELS) {
      app_log(a, "error: figure new W H [ROWS COLS]: the page in millimetres, more "
                 "than 5 each, and at most %d panels", FIG_MAX_PANELS);
      return;
    }
    app_fig_new(a, ws ? (float)atof(ws) : 86, hs ? (float)atof(hs) : 65, rs ? atoi(rs) : 1,
                cs ? atoi(cs) : 1);
  } else if (!strcmp(w, "panel")) {
    char *p = next_word(&rest);
    int k = is_count(p) ? atoi(p) - 1 : -1;
    if (k < 0 || k >= g->fig.npanels) app_log(a, "error: figure panel K, from 1 to %d", g->fig.npanels);
    else g->panel = k;
  } else if (!strcmp(w, "grid")) {
    char *r = next_word(&rest), *c = next_word(&rest);
    if (!is_count(r) || !is_count(c) || !app_fig_grid(a, atoi(r), atoi(c)))
      app_log(a, "error: figure grid ROWS COLS, at most %d panels", FIG_MAX_PANELS);
  } else if (!strcmp(w, "inset")) {
    int k = app_fig_inset(a, panel < g->fig.rows * g->fig.cols ? panel : 0);
    if (k < 0) app_log(a, "error: the figure has no room for another panel");
  } else if (!strcmp(w, "run") || !strcmp(w, "many")) {
    char *x = next_word(&rest), *y = next_word(&rest), *opt = next_word(&rest);
    int cx = x ? col_index(a, x) : -1, cy = y ? col_index(a, y) : -1;
    if (cx < 0 || cy < 0) {
      app_log(a, "error: figure %s X Y: two columns", w);
      return;
    }
    if (!strcmp(w, "run")) {
      app_fig_add_run(a, panel, cx, cy);
    } else if (opt && !strcmp(opt, "split")) {
      bool seen[64] = {0};
      int i, e;
      for (i = 0; i < a->many.n; i++)
        if (a->many.event[i] >= 0 && a->many.event[i] < 64) seen[a->many.event[i]] = true;
      for (e = 0; e < 64; e++)
        if (seen[e]) app_fig_add_runs(a, panel, cx, cy, e);
    } else {
      app_fig_add_runs(a, panel, cx, cy, -1);
    }
  } else if (!strcmp(w, "diagram")) {
    FigDiagram d;
    char *y = next_word(&rest), *o;
    memset(&d, 0, sizeof d);
    d.stable = d.periodic = -1;
    d.any_branch = true;
    if (!y) {
      app_log(a, "error: figure diagram Y [x X] [min] [stable|unstable] [steady|orbits] "
                 "[branch B] [between L1 L2]");
      return;
    }
    snprintf(d.y, sizeof d.y, "%s", y);
    while ((o = next_word(&rest)) != NULL) {
      if (!strcmp(o, "x")) {
        char *x = next_word(&rest);
        if (!x) {
          app_log(a, "error: figure diagram: x takes a name");
          return;
        }
        snprintf(d.x, sizeof d.x, "%s", x);
      } else if (!strcmp(o, "min")) d.which = 1;
      else if (!strcmp(o, "max")) d.which = 0;
      else if (!strcmp(o, "stable")) d.stable = 1;
      else if (!strcmp(o, "unstable")) d.stable = 0;
      else if (!strcmp(o, "steady")) d.periodic = 0;
      else if (!strcmp(o, "orbits")) d.periodic = 1;
      else if (!strcmp(o, "branch")) {
        char *b = next_word(&rest);
        if (!is_number(b)) {
          app_log(a, "error: figure diagram: branch takes the branch's number");
          return;
        }
        d.any_branch = false;
        d.branch = atoi(b);
      } else if (!strcmp(o, "where")) {
        char *c = next_word(&rest), *w = next_word(&rest), *lo = next_word(&rest),
             *hi = next_word(&rest);
        if (!c || !w || (strcmp(w, "min") && strcmp(w, "max")) || !is_number(lo) ||
            !is_number(hi)) {
          app_log(a, "error: figure diagram: where COLUMN max|min LO HI");
          return;
        }
        snprintf(d.where, sizeof d.where, "%s", c);
        d.where_which = !strcmp(w, "min");
        d.where_lo = strtod(lo, NULL);
        d.where_hi = strtod(hi, NULL);
      } else if (!strcmp(o, "between")) {
        char *l1 = next_word(&rest), *l2 = next_word(&rest);
        if (!is_number(l1) || !is_number(l2)) {
          app_log(a, "error: figure diagram: between takes two labels of the diagram");
          return;
        }
        d.lab1 = atoi(l1);
        d.lab2 = atoi(l2);
      } else {
        app_log(a, "error: figure diagram takes x, min, max, stable, unstable, steady, "
                   "orbits, branch, where and between, not '%s'", o);
        return;
      }
    }
    app_fig_add_diagram(a, panel, &d);
  } else if (!strcmp(w, "range")) {
    char *which = next_word(&rest);
    if (which && strcmp(which, "min") && strcmp(which, "max"))
      app_log(a, "error: write figure range, figure range max or figure range min");
    else
      app_fig_add_sweep(a, panel, which && !strcmp(which, "min"));
  } else if (!strcmp(w, "function")) {
    char *e = next_word(&rest), *lo = next_word(&rest), *hi = next_word(&rest);
    if (!e || !is_number(lo) || !is_number(hi))
      app_log(a, "error: figure function FORMULA LO HI (no spaces in it; LO and HI numbers)");
    else app_fig_add_function(a, panel, e, strtod(lo, NULL), strtod(hi, NULL), 400);
  } else if (!strcmp(w, "curve")) {
    char *y = next_word(&rest), *x = next_word(&rest), *lo = next_word(&rest),
         *hi = next_word(&rest);
    int v = x ? app_find_var(a, x) : -1;
    if (!y || v < 0 || !is_number(lo) || !is_number(hi))
      app_log(a, "error: figure curve Y X LO HI (X a variable; LO and HI numbers)");
    else app_fig_add_curve(a, panel, y, v, strtod(lo, NULL), strtod(hi, NULL), 400);
  } else if (!strcmp(w, "eq")) {
    app_fig_add_equilibria(a, panel, a->pp.xvar, a->pp.yvar);
  } else if (!strcmp(w, "from")) {
    char *which = next_word(&rest);
    int k = which ? figure_word(which) : FIG_PHASE;
    if (k < 0)
      app_log(a, "error: write figure from time, phase, auto or auto2");
    else
      app_fig_from_plot(a, (FigureKind)k);
  } else if (!strcmp(w, "title") || !strcmp(w, "xlabel") || !strcmp(w, "ylabel")) {
    FigPanel *p = &g->fig.p[panel];
    char *t = skip_space(rest);
    snprintf(!strcmp(w, "title") ? p->title : w[0] == 'x' ? p->xlabel : p->ylabel, FIG_TEXT, "%s", t);
    g->dirty = true;
    app_fig_sync_echo(a);
  } else if (!strcmp(w, "xlim") || !strcmp(w, "ylim")) {
    FigPanel *p = &g->fig.p[panel];
    char *lo = next_word(&rest), *hi = next_word(&rest);
    bool x = w[0] == 'x';
    if (lo && !strcmp(lo, "auto")) {
      if (x) p->autox = true;
      else p->autoy = true;
    } else if (!is_number(lo) || !is_number(hi) || strtod(lo, NULL) == strtod(hi, NULL)) {
      app_log(a, "error: figure %s LO HI, two different numbers, or figure %s auto", w, w);
      return;
    } else {
      if (x) {
        p->autox = false;
        p->xmin = strtod(lo, NULL);
        p->xmax = strtod(hi, NULL);
      } else {
        p->autoy = false;
        p->ymin = strtod(lo, NULL);
        p->ymax = strtod(hi, NULL);
      }
    }
    g->dirty = true;
    app_fig_sync_echo(a);
  } else if (!strcmp(w, "style")) {
    /* figure style K [color #rrggbb] [line -|--|:|-.|none] [width W]
       [marker o|s|^|D|x|+|*|.|none] [scale SX SY] [label TEXT] */
    char *ks = next_word(&rest);
    FigPanel *p = &g->fig.p[panel];
    int k = is_count(ks) ? atoi(ks) - 1 : -1;
    FigSeries s;
    if (p->nseries == 0) {
      app_log(a, "error: figure style: the panel has no series yet");
      return;
    }
    if (k < 0 || k >= p->nseries) {
      app_log(a, "error: figure style K ...: K from 1 to %d", p->nseries);
      return;
    }
    s = p->s[k]; /* changed only if every option is right */
    if (!fig_style(a, &s, rest)) return;
    p->s[k] = s;
    g->dirty = true;
    app_fig_sync_echo(a);
  } else if (!strcmp(w, "export")) {
    char *f = next_word(&rest), *dpi = next_word(&rest);
    if (!f || (dpi && (!is_count(dpi) || atoi(dpi) < 50 || atoi(dpi) > 2400)))
      app_log(a, "error: figure export FILE.pdf|svg|eps|png [DPI], DPI a whole number "
                 "from 50 to 2400, as in the Figure window");
    else {
      if (dpi) g->fig.dpi = atoi(dpi);
      app_fig_export(a, f);
    }
  } else {
    app_log(a, "error: unknown figure command '%s'; try 'help'", w);
  }
}

void app_command(App *a, const char *line_in) {
  char line[1024], *rest = line, *cmd;
  snprintf(line, sizeof line, "%s", line_in);
  cmd = next_word(&rest);
  if (!cmd) return;
  for (char *c = cmd; *c; c++) *c = (char)tolower((unsigned char)*c);

  if (!strcmp(cmd, "help") || !strcmp(cmd, "?")) {
    cmd_help(a, rest);
  } else if (!strcmp(cmd, "doc")) {
    cmd_doc(a, rest);
  } else if (!strcmp(cmd, "run") || !strcmp(cmd, "go") || !strcmp(cmd, "ig")) {
    char *choice = skip_space(rest);
    if (!strcmp(choice, "backend rust") && !a->batch)
      a->rust_workspace_runs = true;
    else if (!strcmp(choice, "backend c"))
      a->rust_workspace_runs = false;
    else if (*choice) {
      app_log(a, "error: use run or run backend c|rust (Rust curves require a window).");
      return;
    } else {
      app_run_selected(a);
      return;
    }
    app_log(a, "Run button selects %s.",
            a->rust_workspace_runs ? "Rust workspace curves" : "the C reference engine");
  } else if (!strcmp(cmd, "continue") || !strcmp(cmd, "cc")) {
    char *w = next_word(&rest);
    app_continue(a, w ? atof(w) : 0.0);
  } else if (!strcmp(cmd, "toolbox")) {
    toolbox_command(a, rest);
  } else if (!strcmp(cmd, "study")) {
    char *action = next_word(&rest);
    char *arg = skip_space(rest);
    if (action && project_command(a, action, arg)) return;
    if (action && !strcmp(action, "open") && *arg) {
      study_open(a, arg, a->batch || a->ephemeral);
    } else if (action && !strcmp(action, "compare") && *arg) {
      study_compare(a, arg, a->batch || a->ephemeral);
    } else if (action && !strcmp(action, "back") && !*arg) {
      study_back(a);
    } else if (action && !strcmp(action, "export") && *arg) {
      study_export(a, arg);
    } else if (action && !strcmp(action, "close") && !*arg) {
      study_close(a);
    } else if (action && !strcmp(action, "cell")) {
      char *end;
      long r = strtol(arg, &end, 10);
      char *column = skip_space(end);
      long c = strtol(column, &end, 10);
      if (r > 0 && c > 0 && r <= STUDY_MAX && c <= STUDY_MAX && !*skip_space(end))
        study_select(a, (int)r, (int)c);
      else
        app_log(a, "error: study cell ROW COLUMN (positive integers)");
    } else {
      app_log(a, "error: study open FILE | compare FILE | back | cell R C | export FILE | close"
                 " | projects | pin NAME | diff N | restore N | check | save FILE.xpplab"
                 " | inspect FILE.xpplab | cancel");
    }
  } else if (!strcmp(cmd, "rust")) {
    rust_experiment_command(a, rest);
  } else if (!strcmp(cmd, "set")) {
    cmd_set(a, rest);
    if (a->needs_run) app_run_live(a);
  } else if (!strcmp(cmd, "get")) {
    char *n = next_word(&rest);
    double v = 0;
    bool qualified = n && !SDL_strcasecmp(n, "option") && *skip_space(rest);
    if (qualified) n = next_word(&rest);
    if (n && a->model_ok &&
        (qualified ? app_read_option(a, n, &v) : a->eng->api.xppe_get(n, &v)) == XPPE_OK) {
      if ((qualified || (app_find_var(a, n) < 0 && app_find_par(a, n) < 0)) &&
          (!SDL_strcasecmp(n, "meth") || !SDL_strcasecmp(n, "method")))
        app_log(a, "%s = %s", n, app_method_name((int)v)); /* not its number */
      else
        app_log(a, "%s = %.10g", n, v);
    } else
      app_log(a, "error: no value named %s", n ? n : "?");
  } else if (!strcmp(cmd, "whos") || !strcmp(cmd, "who") || !strcmp(cmd, "list")) {
    cmd_whos(a);
  } else if (!strcmp(cmd, "ic")) {
    /* ic last | ic shift | ic read FILE | ic write FILE | ic NAME = FORMULA,
       NAME a variable or a range u[1..20] with [j] in the formula. */
    char line[2100], *w, *eq;
    bool file;
    snprintf(line, sizeof line, "%s", skip_space(rest));
    w = next_word(&rest);
    file = w && (!strcmp(w, "read") || !strcmp(w, "write"));
    if (file && *skip_space(rest)) {
      char *p = skip_space(rest);
      if (!strcmp(w, "read"))
        app_ic_read(a, p);
      else
        app_ic_write(a, p);
    } else if (w && !file && !strcmp(w, "last") && !*skip_space(rest)) {
      app_ic_last(a, false);
    } else if (w && !file && !strcmp(w, "shift") && !*skip_space(rest)) {
      app_ic_last(a, true);
    } else if (w && !file && (eq = strchr(line, '=')) != NULL) {
      char *f = skip_space(eq + 1), *end = f + strlen(f);
      while (end > f && isspace((unsigned char)end[-1])) *--end = '\0';
      for (end = eq; end > line && isspace((unsigned char)end[-1]); end--) {}
      *end = '\0';
      app_ic_formula(a, line, f);
    } else {
      app_log(a, "Write: ic last (from the end of the last run), ic shift (and "
                 "the time goes on), ic read FILE, ic write FILE, or ic NAME = "
                 "FORMULA (NAME a variable or u[1..20], [j] the index)");
    }
  } else if (!strcmp(cmd, "py")) {
    /* py CODE: a line of Python (indented as typed); py alone ends a block
       when one is open, else the command window takes Python. */
    char *code = rest;
    if (*code == ' ') code++; /* the space after py, not the indentation */
    if (*skip_space(code)) {
      pyconsole_send(a, code);
    } else if (pyconsole_waiting()) {
      pyconsole_send(a, ""); /* ends a block (and does nothing otherwise) */
    } else {
      a->py_mode = true;
      app_log(a, "The command window now takes Python (click py> or type :cmd to "
                 "go back to commands).");
      pyconsole_start(a);
    }
  } else if (!strcmp(cmd, "python")) {
    /* python [use PATH | stop]: the console's interpreter */
    char *w = next_word(&rest);
    if (w && !strcmp(w, "use")) {
      char *p = skip_space(rest);
      snprintf(a->python, sizeof a->python, "%s", p);
      pyconsole_stop(a);
      app_log(a, *p ? "The console will use %s." : "The console will look for Python "
                                                   "on the PATH.", p);
    } else if (w && (!strcmp(w, "stop") || !strcmp(w, "restart"))) {
      pyconsole_stop(a);
      app_log(a, "Python stopped; its variables are gone. The next Python line "
                 "starts a fresh one.");
    } else if (w && !strcmp(w, "fetch")) {
      /* python fetch [stop]: XPP Lab's own Python, downloaded once */
      char *x = next_word(&rest);
      if (x && (!strcmp(x, "stop") || !strcmp(x, "cancel")))
        pyfetch_cancel(a);
      else
        pyfetch_start(a);
    } else if (w && !strcmp(w, "install")) {
      /* python install PKG...: pip, with the console's Python */
      char *pkgs = skip_space(rest), py[1100];
      if (!*pkgs)
        app_log(a, "Write: python install PACKAGE ... (for example python install pandas)");
      else if (pyconsole_running())
        pyfetch_pip(a, pyconsole_python(), pkgs);
      else if (a->python[0])
        pyfetch_pip(a, a->python, pkgs);
      else if (pyfetch_python(py, sizeof py))
        pyfetch_pip(a, py, pkgs);
      else
        app_log(a, "error: start the console first (py), so that pip runs with its Python");
    } else if (w) {
      app_log(a, "error: python takes use PATH, stop, fetch [stop] or install "
                 "PACKAGE ...; python alone says which Python the console uses");
    } else {
      char own[1100];
      app_log(a, pyconsole_running() ? "Python is running: %s" : "Python is not running%s",
              pyconsole_running() ? pyconsole_python() : " (py CODE starts it).");
      if (pyfetch_python(own, sizeof own))
        app_log(a, "XPP Lab's own Python: %s", own);
      else
        app_log(a, "XPP Lab's own Python is not installed (python fetch installs it).");
    }
  } else if (!strcmp(cmd, "serve")) {
    /* serve [on | off]: the channel through which Python drives the app */
    char *w = next_word(&rest);
    if (w && !strcmp(w, "off")) {
      channel_stop(a);
      app_log(a, "Python can no longer connect (serve on lets it again).");
    } else if (w && strcmp(w, "on")) {
      app_log(a, "error: write serve, serve on or serve off");
    } else if (a->batch) {
      app_log(a, "error: xpplab-batch has no channel; drive the desktop app instead");
    } else if (channel_start(a)) {
      app_log(a, "Python can connect: import xpplab as xs; app = xs.app.connect() "
                 "(%d connected now).", channel_clients());
    } else {
      app_log(a, "error: the channel for Python could not be opened");
    }
  } else if (!strcmp(cmd, "kinescope") || !strcmp(cmd, "ks")) {
    cmd_kinescope(a, rest);
  } else if (!strcmp(cmd, "click")) {
    /* click X Y: a run from that point of the phase plane; click keep [off]
       keeps each such run (Initial conds > mIce). */
    char *x = next_word(&rest), *y = next_word(&rest);
    if (x && !strcmp(x, "keep")) {
      a->pp.click_keep = !(y && !strcmp(y, "off"));
      a->pp.click_to_start = a->pp.click_to_start || a->pp.click_keep;
    } else if (x && y && is_number(x) && is_number(y)) {
      app_click_start(a, atof(x), atof(y));
    } else {
      app_log(a, "Write: click X Y (a run from that point of the phase plane), "
                 "or click keep [off]");
    }
  } else if (!strcmp(cmd, "eq") || !strcmp(cmd, "equilibrium") ||
             !strcmp(cmd, "sg")) {
    char *w = next_word(&rest);
    if (w && !strcmp(w, "all")) {
      char *g = next_word(&rest);
      app_find_equilibria(a, g ? atoi(g) : 100);
    } else if (w && !strcmp(w, "inspect")) {
      char *s = next_word(&rest), *end = NULL;
      long k = s ? strtol(s, &end, 10) : a->neq;
      if ((s && (end == s || *end)) || next_word(&rest) || k < 1 || k > a->neq)
        app_log(a, "error: run eq first, then use eq inspect [N] with a displayed point number.");
      else
        app_equilibrium_details(a, (int)k - 1);
    } else {
      app_equilibrium(a, NULL);
    }
  } else if (!strcmp(cmd, "nullclines") || !strcmp(cmd, "nn")) {
    /* nullclines [off] | freeze [PAR FROM TO N] | unfreeze | show K | play
       [off]: XPPAUT's Nullcline > New and Freeze. */
    char *w = next_word(&rest);
    if (w && !strcmp(w, "freeze")) {
      char *par = next_word(&rest), *from = next_word(&rest), *to = next_word(&rest),
           *n = next_word(&rest);
      int p = par ? app_find_par(a, par) : -1;
      if (!par)
        app_freeze_nullclines(a);
      else if (p >= 0 && from && to && n && is_number(from) && is_number(to) &&
               is_number(n))
        app_freeze_nullcline_range(a, p, atof(from), atof(to), atoi(n));
      else
        app_log(a, "Write: nullclines freeze, or nullclines freeze PAR FROM TO N "
                   "(N values of the parameter PAR)");
    } else if (w && !strcmp(w, "unfreeze")) {
      app_unfreeze_nullclines(a);
    } else if (w && !strcmp(w, "show")) {
      char *k = next_word(&rest);
      a->pp.show_frozen = k ? atoi(k) : 0;
      if (a->pp.show_frozen < 0 || a->pp.show_frozen > a->pp.nfrozen) a->pp.show_frozen = 0;
      a->pp.play = false;
    } else if (w && !strcmp(w, "play")) {
      char *k = next_word(&rest);
      a->pp.play = a->pp.nfrozen > 1 && !(k && !strcmp(k, "off"));
    } else {
      a->pp.nullclines = !(w && !strcmp(w, "off"));
      a->pp.nc_dirty = true;
      a->echo.nc_written = false;
    }
    a->show_phase = true;
  } else if (!strcmp(cmd, "dirfield") || !strcmp(cmd, "dd")) {
    char *w = next_word(&rest);
    a->pp.dirfield = w ? strcmp(w, "off") != 0 : !a->pp.dirfield;
    a->show_phase = true;
  } else if (!strcmp(cmd, "erase") || !strcmp(cmd, "e")) {
    app_clear_curves(a);
    app_clear_equilibria(a);
    app_status(a, "Erased kept curves and equilibria.");
  } else if (!strcmp(cmd, "freeze")) {
    app_freeze_copy(a);
  } else if (!strcmp(cmd, "fit") || !strcmp(cmd, "wf")) {
    /* XPPAUT's Window > Fit: it only said how to do it by hand */
    a->fit_serial++;
    app_status(a, "Fitted the plots to their data.");
  } else if (!strcmp(cmd, "use")) {
    char *s = next_word(&rest);
    if (s) {
      app_apply_set(a, s);
    } else if (!a->nsets) {
      app_log(a, "error: write use SET; this model has no parameter sets");
    } else { /* it did nothing without a word: say what it takes */
      int i, k;
      char line[1024];
      k = snprintf(line, sizeof line, "error: write use SET, with one of:");
      for (i = 0; i < a->nsets && k < (int)sizeof line - 80; i++)
        k += snprintf(line + k, sizeof line - k, " %s", a->sets[i]);
      app_log(a, "%s", line);
    }
    if (a->needs_run) app_run_live(a);
  } else if (!strcmp(cmd, "sets")) {
    int i;
    for (i = 0; i < a->nsets; i++) app_log(a, "  %s", a->sets[i]);
    if (!a->nsets) app_log(a, "No parameter sets in this model.");
  } else if (!strcmp(cmd, "auto")) {
    cmd_auto(a, rest);
  } else if (!strcmp(cmd, "phase_model")) {
    cmd_phase_model(a, rest);
  } else if (!strcmp(cmd, "phase_compare")) {
    cmd_phase_compare(a, rest);
  } else if (!strcmp(cmd, "phase_locks")) {
    cmd_phase_locks(a, rest);
  } else if (!strcmp(cmd, "phase") || !strcmp(cmd, "isochrons")) {
    cmd_cycle(a, cmd, rest);
  } else if (!strcmp(cmd, "spectrum") || !strcmp(cmd, "psd") ||
             !strcmp(cmd, "fourier") || !strcmp(cmd, "fft") ||
             !strcmp(cmd, "power") || !strcmp(cmd, "hist") ||
             !strcmp(cmd, "hist2d") || !strcmp(cmd, "xcorr") ||
             !strcmp(cmd, "mean") || !strcmp(cmd, "lyap_spectrum") || !strcmp(cmd, "prc") ||
             !strcmp(cmd, "hfun") || !strcmp(cmd, "fitdata") ||
             !strcmp(cmd, "ensemble") || !strcmp(cmd, "linearize") ||
             !strcmp(cmd, "linearise")) {
    cmd_analysis(a, cmd, rest);
  } else if (!strcmp(cmd, "poles")) {
    app_place_poles_text(a, rest);
  } else if (!strcmp(cmd, "locus")) {
    cmd_locus(a, rest);
  } else if (!strcmp(cmd, "lqr")) {
    app_lqr_text(a, rest);
  } else if (!strcmp(cmd, "closedloop") || !strcmp(cmd, "closed")) {
    char *w = next_word(&rest);
    if (w && !strcmp(w, "loop")) w = next_word(&rest);
    app_closed_loop(a, w);
  } else if (!strcmp(cmd, "many")) {
    cmd_many(a, rest);
  } else if (!strcmp(cmd, "shoot")) {
    cmd_shoot(a, rest);
  } else if (!strcmp(cmd, "annotate")) {
    cmd_annotate(a, rest);
  } else if (!strcmp(cmd, "figure") || !strcmp(cmd, "fig")) {
    cmd_figure(a, rest);
  } else if (!strcmp(cmd, "bvp")) {
    /* bvp [tol=T] [maxit=N] [eps=E]: XPPAUT's Bndryval settings */
    double tol = 0, eps = 0, v;
    int maxit = 0, ok = 1;
    char *w, *eq, *end;
    while (ok && (w = next_word(&rest))) {
      if (!(eq = strchr(w, '='))) {
        ok = 0;
        break;
      }
      *eq = '\0';
      v = strtod(eq + 1, &end);
      if (end == eq + 1 || *end || !(v > 0) || !isfinite(v))
        ok = 0;
      else if (!SDL_strcasecmp(w, "tol"))
        tol = v;
      else if (!SDL_strcasecmp(w, "eps"))
        eps = v;
      else if (!SDL_strcasecmp(w, "maxit") && v == (int)v)
        maxit = (int)v;
      else
        ok = 0;
    }
    if (ok)
      app_bvp(a, maxit, tol, eps);
    else
      app_log(a, "error: write bvp [tol=T] [maxit=N] [eps=E], with positive "
                 "numbers (maxit a whole one)");
  } else if (!strcmp(cmd, "ani")) {
    char *p = skip_space(rest);
    if (!strncmp(p, "grab", 4) && (!p[4] || isspace((unsigned char)p[4]))) {
      /* ani grab X Y X2 Y2: press at (X, Y), release at (X2, Y2) */
      double g[4];
      char *w;
      int k, ok = 1;
      p += 4;
      if (!strncmp(skip_space(p), "on", 2) || !strncmp(skip_space(p), "off", 3)) {
        /* ani grab on | off: the Grab mode of the window, for a screenshot */
        a->ani.grab = !strncmp(skip_space(p), "on", 2);
        a->ani.dragging = false;
        a->ani.playing = false;
        a->ani.row = 0;
      } else {
        for (k = 0; k < 4; k++) {
          w = next_word(&p);
          if (!w) {
            ok = 0;
            break;
          }
          g[k] = atof(w);
        }
        if (!ok)
          app_log(a, "Write: ani grab X Y X2 Y2 (press at X Y, release at X2 Y2)");
        else
          app_ani_grab(a, g[0], g[1], g[2], g[3]);
      }
      a->show_ani = true;
      snprintf(a->focus, sizeof a->focus, "animator");
    } else if (!strncmp(p, "nullclines", 10)) {
      /* ani nullclines [PARAM STEPS LO HI]: the curves xnull and ynull draw */
      char *w[4];
      int k;
      p += 10;
      for (k = 0; k < 4; k++) w[k] = next_word(&p);
      if (w[3])
        app_ani_nullclines(a, w[0], atoi(w[1]), atof(w[2]), atof(w[3]));
      else if (!w[0])
        app_ani_nullclines(a, NULL, 0, 0, 0);
      else
        app_log(a, "Write: ani nullclines PAR STEPS LO HI (frozen sets), or "
                   "ani nullclines alone (the current ones)");
      a->show_ani = true;
      snprintf(a->focus, sizeof a->focus, "animator");
    } else if (!strncmp(p, "play", 4) || !strncmp(p, "row ", 4) ||
        !strncmp(p, "stop", 4)) {
      /* ani play | ani stop | ani row N: drive the animator from scripts */
      a->ani.playing = p[0] == 'p';
      a->ani.show_initial = false; /* a row or Play shows the run again */
      if (p[0] == 'r') a->ani.row = atoi(p + 4);
      a->show_ani = true;
      snprintf(a->focus, sizeof a->focus, "animator");
    } else if (!*p && a->ani.loaded) {
      a->show_ani = true;
      snprintf(a->focus, sizeof a->focus, "animator");
    } else if (!*p) {
      app_log(a, "Write: ani FILE.ani (the file's path, or its name next to "
                 "the model)");
    } else if (app_ani_load(a, p)) {
      a->show_ani = true;
      snprintf(a->focus, sizeof a->focus, "animator");
    }
  } else if (!strcmp(cmd, "view3d")) {
    /* view3d [X Y Z] | view3d spin [SPEED | off] | view3d angles THETA PHI */
    char *w[3];
    int k, c;
    for (k = 0; k < 3; k++) w[k] = next_word(&rest);
    if (w[0] && !strcmp(w[0], "spin")) {
      /* view3d spin [DEGREES_PER_SECOND | off] */
      a->v3.spin = !w[1] ? 24.0f : !strcmp(w[1], "off") ? 0.0f : (float)atof(w[1]);
      w[0] = NULL;
    } else if (w[0] && !strcmp(w[0], "angles")) {
      if (w[1]) a->v3.theta = (float)atof(w[1]);
      if (w[2]) a->v3.phi = (float)atof(w[2]);
      w[0] = NULL;
    }
    for (k = 0; k < 3 && w[k]; k++) {
      if ((c = col_index(a, w[k])) < 0) break;
      if (k == 0) a->v3.x = c;
      if (k == 1) a->v3.y = c;
      if (k == 2) a->v3.z = c;
    }
    a->show_view3d = true;
    snprintf(a->focus, sizeof a->focus, "3d");
  } else if (!strcmp(cmd, "sweep") || !strcmp(cmd, "range")) {
    /* range NAME FROM TO [STEPS] [NAME2 FROM2 TO2 [STEPS2]] [VAR | lyap |
       eq] [continue]: NAME is a parameter or a variable (its initial
       value); with VAR the max/min of VAR, with lyap the Liapunov exponent,
       otherwise keep the runs. A second NAME varies a second value with the
       first: on a grid when STEPS2 is given, else both together. */
    char *par = next_word(&rest), *from = next_word(&rest), *to = next_word(&rest);
    char *w, *wd[24];
    if (par && !strcmp(par, "inspect") && !to) {
      char *end = NULL;
      long row = from ? strtol(from, &end, 10) : 0;
      app_range_inspect(a, end && !*end && row > 0 && row <= app_range_count(&a->sw) ? (int)row : 0);
      return;
    }
    int p = par ? app_find_par(a, par) : -1, ic = -1, nw = 0, k, film_fig = -1;
    bool bad = false, film = false;
    if (p < 0 && par) ic = app_find_var(a, par);
    while (nw < 24 && (wd[nw] = next_word(&rest)) != NULL) nw++;
    if ((p < 0 && ic < 0) || !from || !to) {
      app_log(a, "Write: range NAME FROM TO [STEPS] [NAME2 FROM2 TO2 [STEPS2]] "
                 "[VAR | lyap | eq] [continue]   (NAME: a parameter or initial "
                 "value; no VAR keeps the runs; STEPS2 makes a grid)");
    } else if (!is_number(from) || !is_number(to) || !isfinite(atof(from)) || !isfinite(atof(to))) {
      app_log(a, "error: range endpoints must be finite numbers.");
    } else {
      SweepUI previous = a->sw;
      a->sw.over_ic = p < 0;
      a->sw.par = p >= 0 ? p : ic;
      a->sw.from = atof(from);
      a->sw.to = atof(to);
      a->sw.steps = 20;
      a->sw.mode = SWEEP_OVERLAY;
      a->sw.continue_runs = false;
      a->sw.two = false;
      for (k = 0; k < nw; k++) {
        int p2, v2;
        w = wd[k];
        p2 = app_find_par(a, w);
        v2 = p2 < 0 ? app_find_var(a, w) : -1;
        if ((p2 >= 0 || v2 >= 0) && k + 2 < nw && is_number(wd[k + 1]) &&
            is_number(wd[k + 2])) {
          a->sw.two = true;
          a->sw.over_ic2 = p2 < 0;
          a->sw.par2 = p2 >= 0 ? p2 : v2;
          a->sw.from2 = atof(wd[k + 1]);
          a->sw.to2 = atof(wd[k + 2]);
          if (!isfinite(a->sw.from2) || !isfinite(a->sw.to2)) {
            app_log(a, "error: range endpoints must be finite numbers.");
            bad = true;
            break;
          }
          a->sw.grid = false;
          k += 2;
          if (k + 1 < nw && is_number(wd[k + 1])) {
            if (!range_count(a, wd[++k], &a->sw.steps2)) {
              bad = true;
              break;
            }
            a->sw.grid = true;
          }
        } else if (is_number(w)) {
          if (!range_count(a, w, &a->sw.steps)) {
            bad = true;
            break;
          }
        } else if (!strcmp(w, "continue"))
          a->sw.continue_runs = true;
        else if (!strcmp(w, "film"))
          film = true; /* each run captured by the Kinescope */
        else if (film && figure_word(w) >= 0)
          film_fig = figure_word(w);
        else if (!strcmp(w, "lyap") || !strcmp(w, "liapunov"))
          a->sw.mode = SWEEP_LYAPUNOV;
        else if (!strcmp(w, "eq") || !strcmp(w, "equilibria"))
          a->sw.mode = SWEEP_EQUILIBRIA;
        else if (app_find_var(a, w) >= 0) {
          if (a->sw.mode != SWEEP_EQUILIBRIA) a->sw.mode = SWEEP_MAXMIN;
          a->sw.var = app_find_var(a, w);
        } else if (k + 2 < nw && is_number(wd[k + 1]) && is_number(wd[k + 2])) {
          /* A second range under a name the model lacks: do not run the
             first alone with its numbers taken as steps. */
          app_log(a, "error: no parameter or variable called %s", w);
          bad = true;
          break;
        } else
          app_log(a, "note: ignored '%s'", w);
      }
      if (bad)
        a->sw = previous;
      else if (film && a->batch)
        app_log(a, "error: a film is pictures of the window: it needs the desktop app");
      else if (film)
        app_film_range(a, film_fig >= 0 ? film_fig : a->ks.source);
      else
        app_sweep(a);
    }
  } else if (!strcmp(cmd, "open")) {
    char *p = skip_space(rest);
    if (*p)
      app_open(a, p);
    else /* it did nothing, without a word */
      app_log(a, "Write: open FILE.ode (File > Open... chooses one)");
  } else if (!strcmp(cmd, "new")) {
    char *name = next_word(&rest);
    if (!name) app_new_model(a);
    else if (!*skip_space(rest)) app_new_template(a, name);
    else app_log(a, "error: use new with one template name");
  } else if (!strcmp(cmd, "builder")) {
    char *action = next_word(&rest);
    if (!action) {
      a->show_editor = true;
      snprintf(a->focus, sizeof a->focus, "editor");
      return;
    }
    if (!strcmp(action, "backend")) {
      char *backend = skip_space(rest);
      if (!strcmp(backend, "c") || !strcmp(backend, "rust")) {
        app_builder_backend(a, !strcmp(backend, "rust"));
        return;
      }
    } else if (!strcmp(action, "check") && (!*skip_space(rest) || !strcmp(skip_space(rest), "c"))) {
      app_check_editor(a);
      return;
    } else if (!strcmp(action, "check") && !strcmp(skip_space(rest), "rust")) {
      app_builder_compile_rust(a);
      return;
    } else if (!strcmp(action, "par") || !strcmp(action, "init") || !strcmp(action, "number") ||
               !strcmp(action, "option")) {
      char *name = next_word(&rest), *value = next_word(&rest);
      if (name && value && !*skip_space(rest)) {
        int kind = action[0] == 'n' ? XPPE_SOURCE_CONSTANT :
                   action[0] == 'o' ? XPPE_SOURCE_OPTION :
                   action[0] == 'p' ? XPPE_SOURCE_PARAMETER : XPPE_SOURCE_INITIAL;
        app_builder_edit(a, kind, name, value);
        return;
      }
    } else if (!strcmp(action, "expression")) {
      char *word = next_word(&rest), *end, *expression = skip_space(rest);
      if (word && *expression && strlen(line_in) < sizeof line) {
        long source_line = strtol(word, &end, 10);
        if (source_line > 0 && !*end) {
          app_builder_expression(a, (size_t)source_line, expression);
          return;
        }
      }
    } else if (!strcmp(action, "insert") && *skip_space(rest) && strlen(line_in) < sizeof line) {
      app_builder_insert(a, skip_space(rest));
      return;
    } else if (!strcmp(action, "inline")) {
      char *name = next_word(&rest);
      if (name && !*skip_space(rest)) {
        app_builder_manage(a, "par", name, NULL, true);
        return;
      }
    } else if (!strcmp(action, "remove") || !strcmp(action, "rename")) {
      char *kind = next_word(&rest), *name = next_word(&rest);
      bool rename = !strcmp(action, "rename");
      char *replacement = rename ? next_word(&rest) : NULL;
      if (kind && name && (!rename || replacement) && !*skip_space(rest)) {
        app_builder_manage(a, kind, name, replacement, false);
        return;
      }
    } else if ((!strcmp(action, "undo") || !strcmp(action, "redo")) && !*skip_space(rest)) {
      app_builder_history(a, action[0] == 'r');
      return;
    } else if (!strcmp(action, "write") && *skip_space(rest)) {
      app_builder_write(a, skip_space(rest));
      return;
    }
    app_log(a, "Write: builder par NAME VALUE, builder init NAME VALUE, builder number NAME VALUE, builder option NAME VALUE, builder expression LINE FORMULA, builder insert DECLARATION, builder remove KIND NAME, builder inline PARAMETER, builder rename KIND NAME NEW_NAME, builder undo, builder redo, builder check [c|rust] or builder write FILE.ode");
  } else if (!strcmp(cmd, "save")) {
    char *p = skip_space(rest);
    if (*p)
      app_save_editor(a, p);
    else
      app_apply_editor(a);
  } else if (!strcmp(cmd, "export")) {
    /* export FILE.csv|FILE.mat [run|auto|range|analysis|equilibria|nullclines] |
       export FILE.svg|FILE.png [time|phase|auto|auto2] */
    char *file = next_word(&rest), *which = next_word(&rest);
    size_t n = file ? strlen(file) : 0;
    if (!file) {
      app_log(a, "Write export FILE.csv, or export FILE.svg phase.");
    } else if (which && !strcmp(which, "range-evidence")) {
      if (n > 4 && (!SDL_strcasecmp(file + n - 4, ".csv") || !SDL_strcasecmp(file + n - 4, ".mat")))
        app_export_range_evidence(a, file);
      else app_log(a, "error: use a .csv or .mat file for range-evidence.");
    } else if (which && !strcmp(which, "auto-evidence")) {
      app_export_auto_csv(a, file, true);
    } else if (n > 4 && (!SDL_strcasecmp(file + n - 4, ".svg") ||
                         !SDL_strcasecmp(file + n - 4, ".png"))) {
      FigureKind k = FIG_PHASE;
      bool ok = true;
      if (which && !strcmp(which, "time")) k = FIG_TIME;
      if (which && !strcmp(which, "auto")) k = FIG_AUTO;
      if (which && !strcmp(which, "auto2")) k = FIG_AUTO2;
      if (!SDL_strcasecmp(file + n - 4, ".svg")) {
        ok = export_svg(a, k, file);
      } else if (a->batch) {
        app_log(a, "error: a PNG is a picture of the window; without one, export "
                   "the figure as SVG");
        ok = false;
      } else {
        export_png(k, file);
      }
      if (ok) echo_figure(a, k, file);
    } else if (which && !strcmp(which, "rust")) {
      char command[1200];
      snprintf(command, sizeof command, "export %s", file);
      rust_experiment_command(a, command);
    } else if (which && !strcmp(which, "auto")) {
      app_export_auto_csv(a, file, false);
    } else if (which && !strcmp(which, "range")) {
      app_export_range_csv(a, file);
    } else if (which && (!strcmp(which, "nullclines") || !strcmp(which, "nc"))) {
      app_export_nullclines_csv(a, file);
    } else if (which && !strcmp(which, "analysis")) {
      app_export_analysis_csv(a, file);
    } else if (which && !strcmp(which, "equilibria")) {
      app_export_equilibria_csv(a, file);
    } else if (which && !strcmp(which, "many")) {
      app_export_many_csv(a, file);
    } else if (which && !strcmp(which, "locus")) {
      app_export_locus_csv(a, file);
    } else if (which && strcmp(which, "run") != 0) {
      app_log(a, "error: export FILE.csv or FILE.mat takes run, auto, range, range-evidence, analysis, "
                 "equilibria, many or locus, not '%s'", which);
    } else {
      app_export_csv(a, file);
    }
  } else if (!strcmp(cmd, "script")) {
    char *p = skip_space(rest);
    if (*p)
      echo_save(a, p);
    else
      app_log(a, "Write: script FILE.py (saves the session so far as a Python "
                 "script that repeats it)");
  } else if (!strcmp(cmd, "echo")) {
    char *w = next_word(&rest);
    if (w) a->echo.console = strcmp(w, "off") != 0;
    app_log(a, "Actions are %sshown as Python in the command window.",
            a->echo.console ? "" : "no longer ");
  } else if (!strcmp(cmd, "show")) {
    char *w = next_word(&rest);
    if (w && !strcmp(w, "diagnostics")) {
      char report[2048];
      app_run_report(&a->traj, report, sizeof report);
      app_log(a, "%s", report);
      a->show_diagnostics = true;
      snprintf(a->focus, sizeof a->focus, "diagnostics");
    } else if (w && !strcmp(w, "python")) { /* the Workspace's Python tab */
      a->reveal_python = true;
      a->show_workspace = true;
      snprintf(a->focus, sizeof a->focus, "workspace");
    } else if (w && (window_flag(a, w) || !SDL_strncasecmp(w, "kinescope", strlen(w)) ||
                     !SDL_strncasecmp(w, "figure", strlen(w)))) {
      bool *shown = window_flag(a, w);
      if (shown) *shown = true;
      snprintf(a->focus, sizeof a->focus, "%s", w);
    } else { /* any other word did nothing, without a word */
      app_log(a, "error: no window called %s; the windows are %s", w ? w : "?",
              WINDOW_NAMES ", kinescope, figure, python");
    }
  } else if (!strcmp(cmd, "hide")) {
    char *w = next_word(&rest);
    bool *shown = w ? window_flag(a, w) : NULL;
    if (shown)
      *shown = false;
    else
      app_log(a, "error: no window called %s; the windows are %s", w ? w : "?",
              WINDOW_NAMES);
  } else if (!strcmp(cmd, "layout")) {
    /* any word but side made tabs: say so instead */
    char *w = next_word(&rest);
    if (w && (!strcmp(w, "side") || !strcmp(w, "tabs"))) {
      a->layout = !strcmp(w, "side");
      a->reset_layout = true;
    } else {
      app_log(a, "error: write layout side or layout tabs");
    }
  } else if (!strcmp(cmd, "theme")) {
    char *w = next_word(&rest);
    if (w && (!strcmp(w, "dark") || !strcmp(w, "light")))
      a->dark = !strcmp(w, "dark");
    else
      app_log(a, "error: write theme dark or theme light");
  } else if (!strcmp(cmd, "clc") || !strcmp(cmd, "clear")) {
    a->log_len = 0;
    a->log[0] = '\0';
  } else if (!strcmp(cmd, "palette")) {
    palette_command(a, rest);
  } else if (!strcmp(cmd, "quit") || !strcmp(cmd, "exit") || !strcmp(cmd, "fq")) {
    a->quit = true;
  } else {
    app_log(a, "error: unknown command '%s'. Type 'help' for the list.", cmd);
  }
}
