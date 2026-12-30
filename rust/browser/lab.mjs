import {switchFields, doublingFields, doublingCaption, doublingReady, describeSwitch, resetSwitch, showSwitch, switchStatus, switchReady,
        switchGeometry, drawSwitch, switchProblem, switchComputing} from "./equilibrium-switch.mjs";

const byId = id => document.getElementById(id);
const examples = {
    logistic: byId("source").value,
    oscillator:
        "par damp=0.2\nforce(q,p)=-q-damp*p\nx'=v\nv'=force(x,v)\naux energy=(x^2+v^2)/2\ninit x=1,v=0\ndone",
    cycle: "par mu=1\nx'=mu*x-y-(x*x+y*y)*x\ny'=x+mu*y-(x*x+y*y)*y\ninit x=1,y=0\ndone",
    fold: "par mu=1\nx'=mu-x*x\ny'=x-y\nz'=y-z\ninit x=1,y=1,z=1\ndone",
    flip: "par a=.16,sat=1\nrad=a-x*x-y*y\ndec=-.4-sat*(u*u+v*v)\nx'=rad*x-y\ny'=x+rad*y\nu'=dec*u-.5*v+x*u+y*v\nv'=.5*u+dec*v+y*u-x*v\ninit x=.4,y=0,u=0,v=0\ndone",
    pitchfork: "par a=-.4\nx'=x*(a-x*x)\ninit x=0\ndone\n",
    reset: "x'=1\nglobal 1 x-1 {x=0}\ninit x=0\ndone",
    map: "par r=3.2\nx(t+1)=r*x*(1-x)\ninit x=0.2\n@ meth=discrete, dt=1, total=40\ndone",
};
let active = null, rows = [], columns = [], urls = [];
let plottedStability = null;
let plottedSwitch = null;
const switchingAnalysis = kind => ["switch-equilibrium","periodic-double"].includes(kind);

function finish(message) {
    if (active) {
        clearTimeout(active.timer);
        for (const w of active.workers) w.terminate();
        active = null;
    }
    byId("run").disabled = false;
    byId("cancel").disabled = true;
    byId("status").textContent = message;
}
function clearResult() {
    byId("result").hidden = true;
    byId("prepare-restart").hidden = true;
    byId("prepare-restart").onclick = null;
    byId("planar-details").hidden = true;
    byId("planar-details").open = false;
    byId("planar-rows").replaceChildren();
    plottedStability = null;
    plottedSwitch = null;
    resetSwitch();
    rows = [];
    columns = [];
    for (const url of urls) URL.revokeObjectURL(url);
    urls = [];
    for (const id of ["download", "experiment"]) byId(id).removeAttribute("href");
    byId("measurement").textContent = "";
}
function download(id, text, type) {
    const url = URL.createObjectURL(new Blob([text], {type}));
    urls.push(url);
    byId(id).href = url;
}
function draw() {
    if (!rows.length) return;
    const i = Number(byId("state").value), axis = byId("axis").value;
    const cobweb = axis === "cobweb", j = cobweb ? i : Number(axis);
    let points;
    if (cobweb) {
        points = [[rows[0][i], rows[0][i]]];
        for (let k = 1; k < rows.length; k++)
            points.push([rows[k - 1][i], rows[k][i]], [rows[k][i], rows[k][i]]);
    } else
        points = rows.map(r => [r[j], r[i]]);
    const canvas = byId("plot"), ratio = devicePixelRatio || 1;
    const w = canvas.clientWidth, h = canvas.clientHeight;
    canvas.width = Math.round(w * ratio);
    canvas.height = Math.round(h * ratio);
    const ctx = canvas.getContext("2d");
    ctx.scale(ratio, ratio);
    const geometry = plottedSwitch?.arms ? switchGeometry(plottedSwitch, points, j, i) : null;
    const samples = geometry?.extent ?? points;
    const extent = index => [Math.min(...samples.map(p => p[index])), Math.max(...samples.map(p => p[index]))];
    const [xmin, xmax] = extent(0), [ymin, ymax] = extent(1);
    const left = 65, right = w - 15, top = 16, bottom = h - 38;
    function fraction(v, lo, hi) {
        if (lo === hi) return .5;
        return Number.isFinite(hi - lo) ? (v - lo) / (hi - lo) : (v / 2 - lo / 2) / (hi / 2 - lo / 2);
    }
    const px = x => left + fraction(x, xmin, xmax) * (right - left);
    const py = y => bottom - fraction(y, ymin, ymax) * (bottom - top);
    ctx.strokeStyle = "#99afab";
    ctx.beginPath();
    ctx.moveTo(left, top);
    ctx.lineTo(left, bottom);
    ctx.lineTo(right, bottom);
    ctx.stroke();
    ctx.fillStyle = "#27443f";
    ctx.font = "12px system-ui";
    ctx.textAlign = "right";
    ctx.fillText(ymax.toPrecision(4), left - 5, top + 6);
    ctx.fillText(ymin.toPrecision(4), left - 5, bottom);
    ctx.fillText(xmax.toPrecision(4), right, bottom + 16);
    ctx.textAlign = "left";
    ctx.fillText(xmin.toPrecision(4), left, bottom + 16);
    ctx.textAlign = "center";
    ctx.fillText(cobweb ? columns[i] + "(n)" : columns[j], (left + right) / 2, h - 2);
    if (cobweb) {
        ctx.beginPath();
        ctx.moveTo(px(xmin), py(xmin));
        ctx.lineTo(px(xmax), py(xmax));
        ctx.stroke();
    }
    const showLog=plottedStability && columns[i]==="transverse_log_estimate";
    if (showLog && ymin<0 && ymax>0) {
        ctx.strokeStyle="#526964";
        ctx.setLineDash([5,4]);
        ctx.beginPath();
        ctx.moveTo(left,py(0));
        ctx.lineTo(right,py(0));
        ctx.stroke();
        ctx.setLineDash([]);
    }
    ctx.strokeStyle = "#086f63";
    ctx.lineWidth = 1.6;
    if (geometry) {
        const caption = drawSwitch(ctx, px, py, geometry);
        byId("endpoint").textContent = caption;
        canvas.setAttribute("aria-label", columns[i] + " / " + columns[j] + ". " + caption);
        return;
    }
    ctx.beginPath();
    points.forEach(([x, y], k) => k ? ctx.lineTo(px(x), py(y)) : ctx.moveTo(px(x), py(y)));
    ctx.stroke();
    if (showLog) points.forEach(([x,y],k)=>{
        ctx.beginPath();
        ctx.arc(px(x),py(y),3.5,0,2*Math.PI);
        ctx.fillStyle=plottedStability[k].stability==="unresolved"?"white":"#086f63";
        ctx.fill();
        ctx.stroke();
    });
    if (plottedSwitch?.samples) {
        const half = rows[(rows.length-1)/2];
        const caption = doublingCaption(columns[j], columns[i], plottedSwitch.period,
                                        rows[0][i], half[i], rows.at(-1)[i]);
        byId("endpoint").textContent = caption;
        canvas.setAttribute("aria-label", caption);
        return;
    }
    const last = rows.at(-1),
          summary = columns[i] + " at " + columns[0] + " " + last[0].toPrecision(6) + " = " + last[i].toPrecision(8) + ".";
    const caption=summary+(showLog ? " Open circles mark unresolved points. Inspect stability by point for the values." : "");
    byId("endpoint").textContent = caption;
    canvas.setAttribute(
        "aria-label", (cobweb ? "Cobweb" : columns[i] + " versus " + columns[j]) + ". " + caption);
}
function request(session, url, inputs) {
    return new Promise((resolve, reject) => {
        const start = performance.now(), w = new Worker(url, {type: "module"});
        session.workers.add(w);
        w.onerror = e => reject(Error(e.message || "Worker failed."));
        w.onmessage = ({data}) => {
            w.terminate();
            session.workers.delete(w);
            if (data.error)
                reject(Error(data.error));
            else
                resolve({...data, workerMs: performance.now() - start});
        };
        w.postMessage(inputs);
    });
}
function parseCSV(csv) {
    const [header, ...data] = csv.trimEnd().split("\n");
    return {names: header.split(","), values: data.map(line => line.split(",").map(Number))};
}
function compare(left, right, rounded = false) {
    if (left.length !== right.length || !left.length) throw Error("The observation counts differ.");
    let maxAbsolute = 0, storageMismatches = 0;
    for (let i = 0; i < left.length; i++) {
        if (left[i].length !== right[i].length) throw Error("The output widths differ.");
        for (let j = 0; j < left[i].length; j++) {
            const a = left[i][j], b = right[i][j];
            if (!Number.isFinite(a) || !Number.isFinite(b)) throw Error("A comparison value is nonfinite.");
            if (j === 0 &&
                (rounded ? Math.fround(a) !== b : Math.abs(a - b) > 1e-10 * Math.max(1, Math.abs(a))))
                throw Error("The sample times differ.");
            maxAbsolute = Math.max(maxAbsolute, Math.abs(a - b));
            if (rounded && Math.fround(a) !== b) storageMismatches++;
        }
    }
    return {maxAbsolute, storageMismatches};
}
const form = document.querySelector("form");
form.addEventListener("input", () => {
    clearResult();
    finish(switchingAnalysis(byId("analysis").value) ? switchReady() : "Ready.");
});
const descriptors = {
    end:["Right endpoint","1"],
    method:["Mesh method","collocation"],ds:["Arclength step","0.05"],
    checkpoint:["Full mesh checkpoint (hexadecimal)",""], remesh:["New intervals (optional)",""],
    "turn-tol":["Turn bracket width (optional)",""],
    "target-defect":["Anchor defect target (optional)",""], redistributions:["Redistribution passes","0"],
    "guard-defect":["Segment defect limit (optional)",""],
    "min-half-period-separation":["Minimum half-period gap (optional, even uniform mesh)",""],
    "stability-grid":["Planar stability grid (optional)",""],
    kind:["Coordinate kind","parameter"], name:["Parameter or state","mu"], values:["Trial values","0.5,1,1.5"], steps:["Grid steps","128"], levels:["Refinement levels","3"],
    x:["Signal state","x"], y:["Comparison state","y"], bins:["Histogram bins","16"], "max-lag":["Maximum lag (samples)","16"], frequencies:["Frequencies (cycles/time)","0.1,0.2"],
    delta:["State perturbation","0.01,0"], index:["Cycle sample","0"], phases:["Phase curves","4"], reach:["Maximum section distance","0.1"],periods:["Return periods","3"],
    duration:["Measurement duration","10"], interval:["QR interval","1"], transient:["Transient duration","0"],
    dt:["Integration step","0.01"], period:["Period","6.28"], grid:["Mesh intervals","256"], tol:["Tolerance","1e-9"],
    matrix:["Coupling matrix (rows separated by ;)","1,0;0,1"], lags:["Lag samples","64"],
    strength:["Coupling strength","1"], detuning:["Detuning","0"], phase:["Initial phase (cycles)","0.125"],
    odd:["Odd interaction samples","0,1,0,-1"], times:["Observation times","0,1,2,3,4"],
    vary:["Bifurcation parameter","mu"], amplitude:["Orbit amplitude","0.05"],
    axis:["Crossing variable","x"], level:["Crossing level","0"], direction:["Crossing direction","rising"],
    total:["Observation duration","20"], inputs:["Input parameters","mu"], outputs:["Output states","x,y"],
    omega:["Angular frequencies","0.1,1,10"], segments:["Mesh segments","4"], refinements:["Refinements","1"],
    nodes:["Seed nodes (optional)",""], knots:["Collocation time fractions (optional)",""]
};
const fields = {
    "switch-equilibrium":Object.keys(switchFields),
    bvp:["end","grid","tol"],
    "mesh-branch":["method","vary","period","ds","steps","segments","grid","tol","redistributions","turn-tol","guard-defect","min-half-period-separation","stability-grid","nodes","knots"],
    "mesh-restart":["checkpoint","steps","remesh","target-defect","turn-tol","guard-defect","min-half-period-separation","stability-grid"],
    study:["kind","name","values","dt","steps"], convergence:["dt","steps","levels"], statistics:["x","y","steps","dt","bins","max-lag","frequencies"],
    "phase-amplitude":["period","grid","delta","times","index"],isochrons:["period","grid","phases","reach","steps","periods"],"periodic-double":Object.keys(doublingFields),
    spectrum:["duration","interval","transient","dt"], "phase-response":["period","grid","tol"],
    "phase-interaction":["period","grid","tol","matrix","lags","strength","detuning"],
    "phase-drift":["odd","period","strength","detuning","phase","times"], hopf:["vary"],
    "hopf-orbit":["vary","amplitude","grid","tol"], section:["axis","level","direction","total","dt"],
    mimo:["inputs","outputs","omega"], "periodic-multiple":["period","grid","segments","tol","nodes"],
    "periodic-collocation":["period","grid","segments","refinements","redistributions","tol","nodes"]
};
function showAnalysis() {
    const kind = byId("analysis").value;
    const branch = ["branch","periodic-branch"].includes(kind);
    const shooting = ["periodic","periodic-branch"].includes(kind);
    byId("branch-control").hidden = !branch;
    byId("shooting-controls").hidden = !shooting;
    const group=byId("scientific-controls");
    const mesh=["mesh-branch","mesh-restart"].includes(kind);
    const switching=switchingAnalysis(kind);
    const branchFields=kind==="periodic-double" ? doublingFields : switchFields;
    byId("switch-help").hidden=!switching;
    byId("restart-help").hidden=kind!=="mesh-restart";
    byId("mesh-seed-help").hidden=kind!=="mesh-branch";
    byId("restart-file").value="";
    const advanced=Object.hasOwn(fields,kind);
    group.hidden=!advanced;
    group.replaceChildren(...(fields[kind] ?? []).map(key=>{
        const label=document.createElement("label"), input=document.createElement("input");
        label.textContent=switching ? branchFields[key][0] : descriptors[key][0];
        input.id="science-"+key;
        if(mesh && key==="steps") label.textContent="Points including the anchor";
        if(mesh && key==="grid") label.textContent="Integration grid steps";
        input.value=switching ? branchFields[key][2] : (kind==="isochrons" || mesh) && key==="steps" ? "4" : ["periodic-collocation","mesh-branch"].includes(kind) && key==="segments" ? "16" : descriptors[key][1];
        if(key==="checkpoint") {
            label.className="checkpoint";
            input.required=true;
            input.spellcheck=false;
            input.autocomplete="off";
            input.setAttribute("aria-describedby","restart-help");
        } else if (key==="nodes" || key==="knots") {
            // The worker checks the whole request. Never silently truncate a pasted coordinate.
            label.className="checkpoint";
            input.spellcheck=false;
            input.autocomplete="off";
            if (mesh) input.setAttribute("aria-describedby","mesh-seed-help");
        } else if (!switching) input.maxLength=key==="odd"||key==="times" ? 3500 : 256;
        label.append(input);
        return label;
    }));
    if (switching) describeSwitch();
    else group.removeAttribute("lang");
    byId("method").disabled = shooting || advanced;
    byId("dt").disabled = byId("steps").disabled = kind === "periodic" || advanced;
    byId("dt-label").textContent = branch ? "Arclength step" : "Time step";
    byId("steps-label").textContent = branch ? "Branch points" : "Number of steps";
}
byId("analysis").onchange = showAnalysis;
byId("switch-language").oninput = event => event.stopPropagation();
byId("switch-language").onchange = () => {
    describeSwitch();
    if (plottedSwitch) {
        byId("measurement").textContent = showSwitch(plottedSwitch);
        byId("status").textContent = switchStatus(plottedSwitch);
        draw();
    } else if (!active) byId("status").textContent = switchReady();
};
byId("restart-file").onchange = async event => {
    const picker=event.target, file=picker.files[0], field=byId("science-checkpoint");
    if (!field || !file) return;
    field.value="";
    try {
        if (file.size > 4*1024*1024) throw Error("Choose a Rust experiment JSON no larger than 4 MiB.");
        const text=await file.text();
        if (file!==picker.files[0] || !field.isConnected || field.value || active) return;
        let report;
        try { report=JSON.parse(text); }
        catch { throw Error("The selected file is not valid JSON."); }
        const record=report?.science ?? report;
        const hex=record?.checkpoint;
        if (record?.checkpoint_format!=="XPPMSH01-hex" || typeof hex!=="string" ||
            hex.length>22528 || hex.length%2 || !/^[0-9a-f]+$/i.test(hex))
            throw Error("The selected JSON has no usable mesh checkpoint.");
        field.value=hex;
        finish("Checkpoint loaded. Run to verify it against the current model and inputs.");
    } catch (error) {
        if (file===picker.files[0] && field.isConnected && !active) finish(error.message);
    }
};

function planarTable(report,table) {
    const study=report.planar_stability;
    if (!study?.points.length) return table;
    const display=value=>Number.isFinite(value)?value.toExponential(4):"Unavailable";
    const append=(label,point,estimate)=>{
        const row=document.createElement("tr"), name=document.createElement("th");
        name.scope="row";
        name.textContent=label;
        row.append(name);
        for (const value of [point.parameter.toPrecision(8),estimate.stability,
                display(estimate.fine?.log_multiplier),display(estimate.log_resolution_margin),
                estimate.message??"—"]) {
            const cell=document.createElement("td");
            cell.textContent=value;
            row.append(cell);
        }
        byId("planar-rows").append(row);
    };
    study.points.forEach((estimate,i)=>append(String(i+1),report.points[i],estimate));
    study.turns.forEach((estimate,i)=>append("Turn "+(i+1),report.turn_localization.turns[i].point,estimate));
    byId("planar-details").hidden=false;
    // Keep the original table on an incomplete assessment. Missing
    // values must not turn into zeroes on the graph or in the CSV.
    if (study.points.length!==table.values.length ||
        study.points.some(p=>!Number.isFinite(p.fine?.log_multiplier)||!Number.isFinite(p.log_resolution_margin))) return table;
    plottedStability=study.points;
    return {names:[...table.names,"transverse_log_estimate","log_resolution_margin"],
            values:table.values.map((row,i)=>[...row,study.points[i].fine.log_multiplier,study.points[i].log_resolution_margin])};
}

function stabilityText(sample) {
    if (!sample) return "Stability has not been evaluated.";
    const log=sample.fine?.log_multiplier;
    const margin=sample.log_resolution_margin;
    return "Transverse stability "+sample.stability+"."+
        (log==null?"":" Log multiplier "+log.toExponential(3)+".")+
        (margin==null?"":" Resolution margin "+margin.toExponential(3)+".")+
        (sample.message?" "+sample.message+".":"");
}

function offerOrbitGuess(report,analysis) {
    if (report.termination!=="completed" || !report.parameters?.length ||
        !report.nodes?.length || report.nodes.length>64 ||
        report.nodes.length*report.nodes[0].length>511) return;
    const collocation=analysis==="periodic-collocation";
    const button=byId("prepare-restart");
    button.textContent="Use orbit as a branch guess";
    button.hidden=false;
    button.onclick=()=>{
        const nodes=report.nodes.map(row=>row.join(",")).join(";");
        const knots=collocation?report.normalized_edges.join(","):"";
        if (nodes.length+knots.length>7680) {
            finish("This orbit is too large for browser seed input. Use the Python or CLI mesh solver.");
            return;
        }
        clearResult();
        byId("analysis").value="mesh-branch";
        showAnalysis();
        const fields={method:collocation?"collocation":"multiple", vary:report.parameters[0],
            segments:report.nodes.length,period:report.period,grid:report.grid,tol:report.tolerance,nodes,knots};
        for (const [k,v] of Object.entries(fields)) byId("science-"+k).value=String(v);
        byId("science-vary").focus();
        finish("Copied "+report.nodes.length+" orbit nodes. Review the initial state, parameter and step before correcting a new branch.");
    };
}
function offerDoubledGuess(report) {
    if (report.termination!=="completed" || !report.verification) return;
    const {parameter, orbit_parameter, samples, state, grid, period, tolerance} = report;
    // Keep the other overrides and the source phase section. Never import
    // initial values, parameter assignments or code from a downloaded report.
    const overrides = byId("parameters").value.split(/[,\s]+/).filter(
        term => term && term.split("=")[0].toLowerCase() !== parameter.toLowerCase());
    const assignment = parameter + "=" + orbit_parameter;
    const parameters = [...overrides, assignment].join(",");
    if (parameters.length > byId("parameters").maxLength) return;
    const {parent_parameter, grids} = report.verification;
    const ds = Math.sign(orbit_parameter - parent_parameter) * report.amplitude / 10;
    const gap = grids.at(-1).daughters[0].minimum_separation / 2;
    // Copy exact samples and skip the repeated endpoint. Do not silently
    // interpolate an off-grid point or exceed the browser seed limit.
    for (let n=32; n>=16; n-=2) {
        if (grid%n || n*state.length>511) continue;
        const nodes = Array.from({length:n}, (_, i) => samples[i*(grid/n)].join(",")).join(";");
        if (nodes.length>7680) continue;
        const button = byId("prepare-restart");
        button.hidden = false;
        button.onclick = () => {
            byId("analysis").value = "mesh-branch";
            clearResult();
            showAnalysis();
            byId("parameters").value = parameters;
            const fields = {method:"multiple", vary:parameter, segments:n, period, grid, tol:tolerance, ds, nodes,
                            "min-half-period-separation":gap};
            for (const [k,v] of Object.entries(fields)) byId("science-"+k).value=String(v);
            byId("science-ds").focus();
            byId("status").lang = byId("switch-language").value;
            finish(doublingReady(assignment, n));
        };
        break;
    }
}

function meshSummary(report) {
    const messages=[report.discretization+" · "+report.segments+" intervals."];
    if (report.mesh_seed) messages.push("Started from supplied nodes"+(report.mesh_seed.knots?" and time fractions.":"."));
    if (report.message) messages.push(report.message);
    const guard=report.defect_guard;
    if (guard) {
        messages.push(report.points.length+" points passed the segment defect limit "+guard.target.toExponential(3)+".");
        if (guard.checks.at(-1)?.accepted===false)
            messages.push("The rejected candidate is excluded from the branch and restart.");
    }
    const separation=report.half_period_guard;
    if (separation) {
        const last=separation.checks.at(-1);
        messages.push("Minimum required gap "+separation.target.toExponential(3)+" between opposite mesh nodes.");
        if (last?.accepted) messages.push("Last point's smallest gap "+last.minimum.toExponential(3)+".");
        if (last?.accepted===false) messages.push("The rejected candidate is excluded from the branch and restart.");
    }
    if (report.restart_sha256 && report.points.length) {
        const [before] = report.mesh_checks;
        const accepted=report.mesh_checks.filter(c=>c.accepted).at(-1);
        if (!before || before===accepted) messages.push("The first point repeats the verified checkpoint.");
        else messages.push("Corrected the first point from "+before.intervals+" to "+accepted.intervals+
            " intervals. "+report.parameter+" changed from "+before.parameter.toPrecision(10)+" to "+
            accepted.parameter.toPrecision(10)+", period from "+before.period.toPrecision(10)+
            " to "+accepted.period.toPrecision(10)+".");
        if (accepted) messages.push("First-point scaled defect "+accepted.scaled_defect.toExponential(3)+
            ", integration mismatch "+accepted.scaled_integrated_defect.toExponential(3)+".");
        if (report.mesh_checks.some(c=>!c.accepted)) messages.push("Coarsening failed the requested defect check.");
    }
    if (report.fold_brackets.length) messages.push("Parameter reversals between points "+
        report.fold_brackets.map(([a,b])=>(a+1)+" and "+(b+1)).join(", ")+".");
    const stability=report.planar_stability;
    if (stability) {
        const samples=stability.points;
        const counts=["stable","unstable","unresolved"].map(label=>
            samples.filter(p=>p.stability===label).length+" "+label);
        messages.push("Planar stability on "+stability.coarse_grid+" and "+stability.fine_grid+
            " steps per period. "+counts.join(", ")+".");
        if (stability.message && stability.message!==report.message) messages.push(stability.message+".");
        const first=samples.findIndex(p=>p.stability==="unresolved");
        const example=first<0?samples.length-1:first;
        if (example>=0) messages.push("Point "+(example+1)+". "+stabilityText(samples[example]));
    }
    for (const [i,turn] of (report.turn_localization?.turns ?? []).entries()) {
        messages.push("Mesh "+turn.kind+" at "+report.parameter+" = "+turn.point.parameter.toPrecision(10)+
            ", period "+turn.point.period.toPrecision(10)+", bracket width "+turn.width.toExponential(3)+
            ". "+stabilityText(stability?.turns[i]));
    }
    if (report.checkpoint) {
        const button=byId("prepare-restart");
        button.textContent="Prepare restart from point "+(report.checkpoint_index+1);
        button.hidden=false;
        button.onclick=()=>{
            clearResult();
            byId("analysis").value="mesh-restart";
            showAnalysis();
            byId("science-checkpoint").value=report.checkpoint;
            if (guard) byId("science-guard-defect").value=String(guard.target);
            if (separation) byId("science-min-half-period-separation").value=String(separation.target);
            if (stability) byId("science-stability-grid").value=String(stability.fine_grid);
            if (guard?.suggested_intervals) byId("science-remesh").value=String(guard.suggested_intervals);
            byId("science-steps").focus();
            finish(guard?.suggested_intervals ?
                "Checkpoint copied. Review the suggested finer mesh and run to correct the saved point." :
                "Checkpoint copied. Choose the next segment and run to verify the saved point.");
        };
    }
    return messages.join(" ");
}
byId("example").onchange = () => {
    const choice = byId("example").value;
    byId("source").value = examples[choice];
    byId("method").value = "source";
    byId("dt").value = choice === "map" ? "1" : "0.01";
    byId("steps").value = choice === "map" ? "40" : "200";
    byId("parameters").value = "";
    byId("event-mode").value = "";
    if (choice==="fold") {byId("analysis").value="branch";byId("dt").value="-0.05";byId("steps").value="40";}
    else if (choice==="flip") byId("analysis").value="periodic-double";
    else if (choice==="pitchfork") byId("analysis").value="switch-equilibrium";
    else if (choice==="cycle") {byId("analysis").value="periodic";byId("dt").value=".05";byId("steps").value="12";byId("vary").value="mu";}
    else if (["branch","periodic","periodic-branch","switch-equilibrium","periodic-double"].includes(byId("analysis").value)) byId("analysis").value="trajectory";
    showAnalysis();
    if (choice==="flip") {
        byId("science-period").value=String(2*Math.PI);
        byId("science-vary").value="a";
        byId("science-grid").value="512";
        byId("science-tol").value="1e-10";
        byId("science-verify-radius").value="0.01";
    }
};
form.addEventListener("submit", async e => {
    e.preventDefault();
    if (active) return;
    clearResult();
    if (switchingAnalysis(byId("analysis").value)) describeSwitch();
    const input = {
        source: byId("source").value,
        dt: byId("dt").disabled ? 1 : byId("dt").valueAsNumber,
        steps: byId("steps").disabled ? 1 : byId("steps").valueAsNumber,
        ...(byId("shooting-controls").hidden ? {} : {period:byId("period").valueAsNumber,
            grid:byId("grid").valueAsNumber, tol:byId("tol").valueAsNumber}),
        method: byId("method").value,
        evaluator:byId("rhs-evaluator").value,
        parameters: byId("parameters").value.trim(),
        analysis: byId("analysis").value==="mesh-restart" ? "mesh-branch" : byId("analysis").value,
        scienceOptions:Object.fromEntries(Array.from(byId("scientific-controls").querySelectorAll("input")).filter(e=>e.value.trim()).map(e=>["--"+e.id.slice(8),e.value.trim()])),
        vary: byId("vary").value.trim(),
        eventMode:byId("event-mode").value || null,
        seed: byId("seed").value ? byId("seed").valueAsNumber : null
    };
    if (new TextEncoder().encode(input.source).length > 16384) return finish("Source exceeds 16 KiB.");
    const session = {
        workers: new Set(),
        timer: setTimeout(() => finish("The experiment reached its 10-second time limit."), 10000)
    };
    active = session;
    byId("run").disabled = true;
    byId("cancel").disabled = false;
    byId("status").textContent = switchingAnalysis(input.analysis) ? switchComputing() : "Computing…";
    try {
        const files = Array.from(byId("resources").files);
        if (files.length>8 || files.some(f=>f.size>16384)) throw Error("Select up to eight local files, each at most 16 KiB.");
        input.resources=await Promise.all(files.map(async f=>({name:f.name, content:new TextDecoder("utf-8",{fatal:true}).decode(await f.arrayBuffer())})));
        if (active !== session) return;
        const native = await request(session, "./worker.mjs", input);
        if (active !== session) return;
        let measurement = "", observations = null, comparison = null;
        if (native.equilibrium) {
            const eq = native.equilibrium;
            measurement = "State (" + eq.state.join(", ") + ") · " + eq.stability + " · residual " +
                eq.residual.toExponential(3) + " · " + eq.iterations + " Newton iterations.";
            byId("trajectory").textContent = "Local equilibrium";
            byId("endpoint").textContent = "Eigenvalues (real, imaginary) " +
                eq.eigenvalues.map(p => "(" + p.join(", ") + ")").join(", ") + ".";
        } else {
            if (native.science) {
                observations=native.table;
                measurement=native.summary;
                if (switchingAnalysis(input.analysis)) {
                    plottedSwitch=native.science;
                    if (input.analysis==="periodic-double") offerDoubledGuess(plottedSwitch);
                    measurement=showSwitch(plottedSwitch);
                    if (plottedSwitch.arms)
                        observations={...native.table,names:[plottedSwitch.parameter,...native.table.names.slice(1)]};
                } else if (input.analysis==="mesh-branch") {
                    measurement+=". "+meshSummary(native.science);
                    observations=planarTable(native.science,observations);
                } else if (["periodic-multiple","periodic-collocation"].includes(input.analysis)) {
                    offerOrbitGuess(native.science,input.analysis);
                }
            } else if (native.periodic) {
                const p=native.periodic;
                if (p.analysis === "periodic_orbit") {
                    observations={names:["time",...p.states],values:p.times.map((t,i)=>[t,...p.samples[i]])};
                    measurement="Period "+p.period.toPrecision(10)+" · "+p.stability+" · closure residual "+p.residual.toExponential(3)+
                        " · Floquet multipliers "+p.multipliers.map(([re,im],i)=>"("+re.toPrecision(7)+", "+im.toPrecision(4)+")"+(i===p.neutral_index?" neutral":"")).join(", ")+".";
                } else {
                    observations={names:[p.parameter,"period",...p.states.map(n=>"min "+n),...p.states.map(n=>"max "+n)],
                        values:p.points.map(q=>[q.parameter,q.period,...q.minima,...q.maxima])};
                    measurement=p.termination+" · "+p.fold_brackets.length+" fold brackets"+(p.message?" · "+p.message:"")+".";
                }
            } else if (native.branch) {
                const b=native.branch;
                observations = {names:[b.parameter,...b.states], values:b.points.map(p=>[p.parameter,...p.state])};
                measurement = b.special.length ? b.special.map(p=>p.kind.replaceAll("_"," ")+" at "+b.parameter+" = "+p.point.parameter.toPrecision(8)).join(" · ") : "No localized crossing on this interval.";
            } else observations = parseCSV(native.csv);
            if (input.analysis === "compare") {
                if (input.parameters || input.seed!==null || input.resources.length || native.diagnostics.dynamics!=="ordinary" || !["rk4", "discrete"].includes(native.method))
                    throw Error(
                        "The C comparison accepts RK4 or maps. Enter parameter values in the shared model source.");
                const cref = await request(session, "../lab/assets/worker.mjs", {
                    model: "custom",
                    source: input.source,
                    method: "rungekutta",
                    iterations: String(input.steps),
                    dt: String(input.dt),
                    total: String(input.dt * input.steps)
                });
                if (active !== session) return;
                const cNames = cref.names.map(n => n.toLowerCase());
                if (cNames[0] === "t") cNames[0] = "time";
                if (cNames.join(",") !== observations.names.join(","))
                    throw Error("Output column names differ.");
                const c = cref.diagnostics, r = native.diagnostics;
                const sameTime=(x,y)=>Number.isFinite(x)&&Number.isFinite(y)&&Math.abs(x-y)<=1e-9*Math.max(1,Math.abs(x),Math.abs(y));
                if (!c || c.status!==r.status || !sameTime(c.requested_end_time,r.requested_end_time) || !sameTime(c.solver_time,r.solver_time))
                    throw Error("Termination or endpoints differ. C "+JSON.stringify(c)+" · Rust "+JSON.stringify(r));
                comparison = {
                    diagnostics: {c, rust:r},
                    ...compare(
                        observations.values,
                        Array.from(cref.columns[0], (_, i) => cref.columns.map(c => c[i])), true),
                    cWorkerMs: cref.workerMs,
                    rustWorkerMs: native.workerMs
                };
                measurement = "Maximum absolute difference " + comparison.maxAbsolute.toExponential(3) +
                    " · " + comparison.storageMismatches +
                    " cells differ at C storage precision · worker round trips Rust " +
                    native.workerMs.toFixed(1) + " ms, C " + cref.workerMs.toFixed(1) + " ms.";
            } else if (input.analysis === "refinement") {
                if (["bs32","dopri5","qualrk","discrete","volterra"].includes(native.method) || input.steps > 4000)
                    throw Error("Refinement requires a fixed-step continuous method and at most 4000 coarse steps.");
                const fine = await request(
                    session, "./worker.mjs", {...input, dt: input.dt / 2, steps: 2 * input.steps});
                if (active !== session) return;
                const values = parseCSV(fine.csv).values;
                comparison = compare(observations.values, values.filter((_, i) => i % 2 === 0));
                measurement = "Maximum change after halving the time step " +
                    comparison.maxAbsolute.toExponential(3) + ".";
            }
            rows = observations.values;
            columns = observations.names;
            if (!rows.length && !native.science) throw Error("No observations were stored for these settings.");
            if (!rows.length && !plottedSwitch) byId("endpoint").textContent="No numerical rows for these settings.";
            byId("trajectory").textContent = "Trajectory";
            byId("state").replaceChildren(...columns.slice(1).map((n, i) => new Option(n, String(i + 1))));
            byId("axis").replaceChildren(...columns.map((n, i) => new Option(n, String(i))));
            if (plottedSwitch?.samples && rows.length) {
                // Pick the coordinate that best distinguishes the consecutive turns.
                const middle=rows[(rows.length-1)/2];
                const gaps=rows[0].slice(1).map((value,k)=>Math.abs(value-middle[k+1]));
                byId("state").value=String(1+gaps.indexOf(Math.max(...gaps)));
            }
            if (plottedStability) byId("state").value=String(columns.indexOf("transverse_log_estimate"));
            if (native.method === "discrete" && columns.length === 2 && rows.length === input.steps + 1) {
                byId("axis").add(new Option("Cobweb", "cobweb"));
                byId("axis").value = "cobweb";
            }
            if (native.periodic) {
                const orbit=native.periodic.analysis==="periodic_orbit";
                byId("trajectory").textContent=orbit ? "Periodic orbit" : "Periodic orbit branch";
                if (orbit) {byId("axis").value="1";byId("state").value="2";}
            }
            if (native.science) byId("trajectory").textContent=byId("analysis").selectedOptions[0].textContent;
            if (native.branch) byId("trajectory").textContent="Equilibrium branch";
            download("download",native.csv ?? [columns,...rows].map(r=>r.join(",")).join("\n")+"\n","text/csv");
        }
        for (const id of ["axes", "plot", "download"]) byId(id).hidden = !!native.equilibrium ||
            ((id!=="download" || !!plottedSwitch || !!native.science?.half_period_guard) &&
             !!native.science && !rows.length);
        byId("measurement").textContent = measurement;
        download(
            "experiment",
            JSON.stringify(
                {
                    schema: 2,
                    backend: "rust",
                    ...input,
                    effectiveMethod: native.method,
                    rhsEvaluations: native.rhsEvaluations,
                    computationMs: native.computationMs,
                    observations,
                    equilibrium: native.equilibrium,
                    branch: native.branch,
                    periodic: native.periodic,
                    science: native.science,
                    diagnostics: native.diagnostics,
                    comparison
                },
                null, 2),
            "application/json");
        byId("result").hidden = false;
        if (observations) draw();
        finish(
            plottedSwitch ? switchStatus(plottedSwitch) :
            native.science ? rows.length+" numerical rows · "+native.science.termination+"." :
            native.periodic ? rows.length + (native.periodic.analysis==="periodic_orbit" ? " orbit samples." : " periodic solutions.") :
            native.branch ? rows.length + " equilibrium points." : observations ? rows.length + " samples · " + native.rhsEvaluations + " equation evaluations." :
                           "Equilibrium search completed.");
    } catch (error) {
        if (active === session) {
            clearResult();
            if (switchingAnalysis(input.analysis)) {
                describeSwitch();
                finish(switchProblem(error.message));
            } else finish(error.message);
        }
    }
});
byId("cancel").onclick = () => finish("Cancelled.");
byId("state").onchange = byId("axis").onchange = draw;
window.addEventListener("resize", draw);
