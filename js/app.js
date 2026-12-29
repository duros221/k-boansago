(function () {
  const TYPE_COLORS = {
    "해킹": "#1f3a5f",
    "위탁·공급망": "#e07a1f",
    "계정 도용": "#2a9d8f",
    "랜섬웨어(추정 포함)": "#c8102e",
    "설정오류·노출": "#d4a017",
    "관리 부실(분실)": "#8a8f98",
    "기타 유출": "#7b61a8",
    "유출": "#7b61a8",
    "랜섬웨어": "#c8102e",
    "해킹(랜섬웨어 추정)": "#c8102e",
  };
  const TYPE_ORDER = [
    "해킹",
    "위탁·공급망",
    "계정 도용",
    "랜섬웨어(추정 포함)",
    "설정오류·노출",
    "관리 부실(분실)",
    "기타 유출",
  ];
  const FILTER_TYPES = [
    "해킹",
    "위탁·공급망",
    "계정 도용",
    "설정오류·노출",
    "랜섬웨어",
    "관리 부실(분실)",
    "유출",
    "해킹(랜섬웨어 추정)",
  ];
  const TIMELINE_COLORS = {
    open: "#c8102e",
    pending: "#d4a017",
    done: "#2a9d8f",
    closed: "#8a8f98",
  };

  const state = { view: "개요", month: "전체", type: "전체", sort: "최신", q: "", comp: false };
  let SITE = null;
  let INC = [];
  let PROGRAMS = [];

  function esc(s) {
    return String(s).replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));
  }

  function kstParts(date) {
    const fmt = new Intl.DateTimeFormat("en-CA", {
      timeZone: "Asia/Seoul",
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
      hour: "2-digit",
      minute: "2-digit",
      hourCycle: "h23",
    });
    const parts = Object.fromEntries(fmt.formatToParts(date).map((p) => [p.type, p.value]));
    return parts;
  }

  function todayKst() {
    const p = kstParts(new Date());
    return `${p.year}-${p.month}-${p.day}`;
  }

  function addDaysIso(iso, days) {
    const [y, m, d] = iso.split("-").map(Number);
    const dt = new Date(Date.UTC(y, m - 1, d + days));
    const yy = dt.getUTCFullYear();
    const mm = String(dt.getUTCMonth() + 1).padStart(2, "0");
    const dd = String(dt.getUTCDate()).padStart(2, "0");
    return `${yy}-${mm}-${dd}`;
  }

  function weekWindow(today) {
    return { start: addDaysIso(today, -6), end: today };
  }

  function weekRangeLabel(start, end) {
    if (start.slice(0, 4) === end.slice(0, 4)) {
      return `${formatKoreanDate(start)} ~ ${Number(end.slice(5, 7))}월 ${Number(end.slice(8, 10))}일`;
    }
    return `${formatKoreanDate(start)} ~ ${formatKoreanDate(end)}`;
  }

  function formatKstStamp(iso) {
    const d = new Date(iso);
    const p = kstParts(d);
    return `${p.year}년 ${Number(p.month)}월 ${Number(p.day)}일 ${p.hour}:${p.minute} KST`;
  }

  function formatDotDate(iso, withYear) {
    const [y, m, d] = iso.split("-");
    return withYear ? `${y}.${m}.${d}` : `${m}.${d}`;
  }

  function formatKoreanDate(iso) {
    const [y, m, d] = iso.split("-");
    return `${y}년 ${Number(m)}월 ${Number(d)}일`;
  }

  function yearsIn(dates) {
    return new Set(dates.map((d) => d.slice(0, 4)));
  }

  function multiYearIncidents() {
    return yearsIn(INC.map((x) => x.date)).size > 1;
  }

  function tableDate(iso) {
    if (multiYearIncidents()) return iso.replace(/-/g, "/");
    return iso.slice(5).replace("-", "/");
  }

  function monthKey(iso) {
    return iso.slice(0, 7);
  }

  function monthLabel(ym) {
    const [y, m] = ym.split("-");
    if (multiYearIncidents() || yearsIn([SITE.periodStart, todayKst(), ...INC.map((x) => x.date)]).size > 1) {
      return `${y}년 ${Number(m)}월`;
    }
    return `${Number(m)}월`;
  }

  function periodEnd() {
    const dates = [SITE.periodStart, SITE.lastUpdated.slice(0, 10), ...INC.map((x) => x.date)];
    return dates.sort().slice(-1)[0];
  }

  function typeGroup(t) {
    if (t === "랜섬웨어" || t === "해킹(랜섬웨어 추정)") return "랜섬웨어(추정 포함)";
    if (t === "유출") return "기타 유출";
    return t;
  }

  function tagClass(t) {
    if (t.includes("공급망")) return "supply";
    if (t.includes("랜섬")) return "ransom";
    return "";
  }

  function gcAttr(name, title) {
    return ` data-gc-event="${esc(name)}" data-gc-title="${esc(title || name)}"`;
  }

  function srcLink(x) {
    const ev = window.BoanAnalytics.eventName(["출처", x.org, x.srcLabel]);
    return (
      '<a href="' +
      esc(x.src) +
      '" target="_blank" rel="noopener noreferrer"' +
      gcAttr(ev, ev) +
      ">" +
      esc(x.srcLabel) +
      " ↗</a>"
    );
  }

  function fillTemplate(tpl, vars) {
    return String(tpl).replace(/\{(\w+)\}/g, (_, k) => (vars[k] != null ? String(vars[k]) : ""));
  }

  function announcedCount() {
    return INC.filter((x) => x.compKind === "발표").length;
  }

  function supplyCount() {
    return INC.filter((x) => x.type === "위탁·공급망").length;
  }

  function vars() {
    return {
      incidentCount: INC.length,
      compAnnounced: announcedCount(),
      supplyCount: supplyCount(),
    };
  }

  function isExpiredProgram(p, today) {
    if (!p.deadline) return false;
    if (p.status === "done") return false;
    return today > p.deadline;
  }

  function programView(p, today) {
    const expired = isExpiredProgram(p, today);
    if (!expired) return { ...p, expired: false, viewStatus: p.status, viewBadge: p.badge };
    return {
      ...p,
      expired: true,
      viewStatus: "closed",
      viewBadge: p.status === "closed" ? p.badge : "기한 지남",
    };
  }

  function timelineView(item, today) {
    if (item.kind === "open" && today > item.date) {
      return { ...item, kind: "closed", statusLabel: "기한 지남" };
    }
    if (item.kind === "pending" && today > item.date) {
      return { ...item, kind: "done", statusLabel: "기한 지남" };
    }
    return item;
  }

  function renderHeader() {
    const start = SITE.periodStart;
    const end = periodEnd();
    const sameYear = start.slice(0, 4) === end.slice(0, 4);
    const period = `${formatDotDate(start, true)} ~ ${formatDotDate(end, !sameYear)}`;
    const updated = formatKstStamp(SITE.lastUpdated);
    document.getElementById("mast-meta").textContent =
      `대상 기간 ${period} · 마지막 업데이트 ${updated}`;
    document.getElementById("deck").textContent = fillTemplate(SITE.intro, vars());
    const desc = `${formatKoreanDate(start)}부터 ${formatKoreanDate(end)}까지 공개된 국내 주요 보안사고의 규모, 원인, 후속조치, 보상 프로그램과 신청 링크를 정리한 보고서`;
    const meta = document.querySelector('meta[name="description"]');
    if (meta) meta.setAttribute("content", desc);
  }

  function renderKpis() {
    document.getElementById("kpis").innerHTML = SITE.kpis
      .map(
        (k) =>
          `<div class="kpi${k.hot ? " hot" : ""}"><div class="n">${esc(k.value)}<small>${esc(k.unit)}</small></div><div class="l">${esc(k.label)}</div></div>`
      )
      .join("");
  }

  function renderMonthly() {
    const pts = SITE.monthlyTrend.points;
    const max = Math.max(...pts.map((p) => p.count), 1);
    const n = pts.length;
    const left = 40;
    const right = 620;
    const width = 62;
    const gap = n === 1 ? 0 : (right - left - width * n) / (n - 1);
    const base = 250;
    const chartH = 199.5;
    const bars = pts
      .map((p, i) => {
        const x = left + i * (width + gap);
        const h = Math.max(2, (p.count / max) * chartH);
        const y = base - h;
        const cx = x + width / 2;
        const fill = p.highlight || i === n - 1 ? "#c8102e" : "#1f3a5f";
        return `<rect x="${x.toFixed(1)}" y="${y.toFixed(1)}" width="${width}" height="${h.toFixed(1)}" rx="4" fill="${fill}"/><text x="${cx.toFixed(1)}" y="${(y - 10).toFixed(1)}" text-anchor="middle" class="bv">${p.count}</text><text x="${cx.toFixed(1)}" y="276" text-anchor="middle" class="bl">${esc(p.label)}</text>`;
      })
      .join("");
    const aria = `월별 국내 보안사고 건수: ${pts.map((p) => `${p.label} ${p.count}건`).join(", ")}`;
    document.getElementById("monthly-panel").innerHTML = `
      <h3>${esc(SITE.monthlyTrend.title)}</h3>
      <p class="sub">${esc(SITE.monthlyTrend.subtitle)}</p>
      <svg viewBox="0 0 640 300" role="img" aria-label="${esc(aria)}">
        <line x1="30" x2="620" y1="250.0" y2="250.0" class="gl"/>
        <line x1="30" x2="620" y1="202.3" y2="202.3" class="gl"/>
        <line x1="30" x2="620" y1="154.5" y2="154.5" class="gl"/>
        <line x1="30" x2="620" y1="106.8" y2="106.8" class="gl"/>
        <line x1="30" x2="620" y1="59.1" y2="59.1" class="gl"/>
        ${bars}
      </svg>`;
  }

  function renderPrivacy() {
    const p = SITE.privacyReports;
    const maxW = 300;
    const lastW = Math.max(8, (p.lastYearCount / p.thisYearCount) * maxW);
    document.getElementById("privacy-panel").innerHTML = `
      <h3>${esc(p.title)}</h3>
      <p class="sub">${esc(p.subtitle)}</p>
      <svg viewBox="0 0 520 230" role="img" aria-label="개인정보 유출 신고: ${esc(p.lastYearLabel)} ${p.lastYearCount.toLocaleString("ko-KR")}건, ${esc(p.thisYearLabel)} ${p.thisYearCount.toLocaleString("ko-KR")}건">
        <text x="120" y="201" text-anchor="end" class="hn">${esc(p.lastYearLabel)}</text>
        <rect x="130" y="182" width="${lastW.toFixed(1)}" height="26" rx="3" fill="#9aa3ad"/><text x="${(130 + lastW + 8).toFixed(1)}" y="201" class="hv">${p.lastYearCount.toLocaleString("ko-KR")}건</text>
        <text x="120" y="151" text-anchor="end" class="hn">${esc(p.thisYearLabel)}</text>
        <rect x="130" y="132" width="${maxW}" height="26" rx="3" fill="#c8102e"/><text x="436" y="151" class="hv">${p.thisYearCount.toLocaleString("ko-KR")}건</text>
        <text x="130" y="70" class="bv" style="font-size:34px;fill:#c8102e">${esc(p.ratioText)}</text>
        <text x="130" y="96" class="bl">${esc(p.caption)}</text>
      </svg>`;
  }

  function shortScaleLabel(x) {
    if (x.chartLabel) return x.chartLabel;
    return x.org;
  }

  function shortScaleText(x) {
    if (x.chartScale) return x.chartScale;
    return x.scale;
  }

  const WEEK_FEATURED = 4;

  function weekIncidents(today) {
    const { start, end } = weekWindow(today);
    return INC.filter((x) => x.date >= start && x.date <= end);
  }

  function rankWeekIncidents(rows) {
    return rows.slice().sort((a, b) => {
      if (a.date !== b.date) return b.date.localeCompare(a.date);
      const as = a.size == null ? -1 : a.size;
      const bs = b.size == null ? -1 : b.size;
      if (bs !== as) return bs - as;
      return a.org.localeCompare(b.org, "ko");
    });
  }

  function weekCardDate(iso, start, end) {
    if (start.slice(0, 4) !== end.slice(0, 4) || multiYearIncidents()) return iso.replace(/-/g, "/");
    return iso.slice(5).replace("-", "/");
  }

  function weekCard(x, featured, start, end) {
    const kindClass =
      x.compKind === "발표" ? "open" : x.compKind === "조건부·검토" ? "auto" : "closed";
    return `<article class="wcard${featured ? " featured" : ""}">
      <header>
        <time datetime="${esc(x.date)}">${esc(weekCardDate(x.date, start, end))}</time>
        <span class="tag ${tagClass(x.type)}">${esc(x.type)}</span>
      </header>
      <h3>${esc(x.org)}</h3>
      <p class="wscale">${esc(x.scale)}</p>
      <dl>
        <dt>원인</dt><dd>${esc(x.cause)}</dd>
        <dt>후속조치</dt><dd>${esc(x.follow)}</dd>
        <dt>보상</dt><dd><span class="badge ${kindClass}">${esc(x.compKind)}</span> ${esc(x.comp)}</dd>
      </dl>
      <p class="wsrc">${srcLink(x)}</p>
    </article>`;
  }

  function renderWeek() {
    const today = todayKst();
    const { start, end } = weekWindow(today);
    const range = weekRangeLabel(start, end);
    const rows = rankWeekIncidents(weekIncidents(today));
    const panel = document.getElementById("week-panel");
    if (!rows.length) {
      panel.innerHTML = `<div class="week-hero empty">
        <div class="week-count"><span class="n">0<small>건</small></span><span class="l">지난 일주일 주요 사고</span></div>
        <div class="week-copy">
          <p class="week-range">${esc(range)}</p>
          <p>이 기간에 공개된 주요 사고가 없어요. 날짜는 사고 공개일 기준이며, 한국시간 오늘을 포함한 최근 7일입니다.</p>
        </div>
      </div>`;
      return;
    }
    const featured = rows.slice(0, WEEK_FEATURED);
    const rest = rows.slice(WEEK_FEATURED);
    const restBlock = rest.length
      ? `<div class="week-rest" id="week-rest" hidden>${rest.map((x) => weekCard(x, false, start, end)).join("")}</div>
         <button type="button" class="week-more" id="week-more" aria-expanded="false" aria-controls="week-rest">나머지 ${rest.length}건 보기</button>`
      : "";
    panel.innerHTML = `<div class="week-hero">
        <div class="week-count"><span class="n">${rows.length}<small>건</small></span><span class="l">지난 일주일 주요 사고</span></div>
        <div class="week-copy">
          <p class="week-range">${esc(range)}</p>
          <p>공개일 기준으로 모았습니다. 한국시간 오늘을 포함한 최근 7일이며, 최근에 공개된 사고를 먼저 보여 줍니다.</p>
        </div>
      </div>
      <div class="week-cards">${featured.map((x) => weekCard(x, true, start, end)).join("")}</div>
      ${restBlock}`;
  }

  function renderScale() {
    const ranked = INC.filter((x) => x.size != null)
      .slice()
      .sort((a, b) => b.size - a.size)
      .slice(0, 10);
    const max = ranked.length ? ranked[0].size : 1;
    const rowH = 40;
    const top = 10;
    const height = top + ranked.length * rowH + 6;
    const rows = ranked
      .map((x, i) => {
        const y = top + i * rowH;
        const w = Math.max(8, (x.size / max) * 340);
        const color = TYPE_COLORS[x.type] || TYPE_COLORS[typeGroup(x.type)] || "#1f3a5f";
        return `<text x="200" y="${y + 18}" text-anchor="end" class="hn">${esc(shortScaleLabel(x))}</text><rect x="210" y="${y}" width="${w.toFixed(1)}" height="26" rx="3" fill="${color}"/><text x="${(218 + w).toFixed(1)}" y="${y + 18}" class="hv">${esc(shortScaleText(x))}</text>`;
      })
      .join("");
    document.getElementById("scale-panel").innerHTML = `
      <h3>주요 사고 ${INC.length}건 가운데 규모 상위 ${ranked.length}곳</h3>
      <p class="sub">${esc(SITE.scaleNote)}</p>
      <svg viewBox="0 0 720 ${height}" role="img" aria-label="피해 규모 상위 ${ranked.length}개 사고 막대그래프">${rows}</svg>
      <ul class="legend"><li><span class="sw" style="background:#1f3a5f"></span>해킹</li><li><span class="sw" style="background:#e07a1f"></span>위탁·공급망</li><li><span class="sw" style="background:#2a9d8f"></span>계정 도용</li><li><span class="sw" style="background:#7b61a8"></span>기타 유출</li><li><span class="sw" style="background:#8a8f98"></span>관리 부실(분실)</li></ul>`;
  }

  function renderTypes() {
    const counts = {};
    INC.forEach((x) => {
      const g = typeGroup(x.type);
      counts[g] = (counts[g] || 0) + 1;
    });
    const groups = TYPE_ORDER.filter((g) => counts[g]).concat(
      Object.keys(counts).filter((g) => !TYPE_ORDER.includes(g))
    );
    const total = INC.length || 1;
    let x = 0;
    const segs = groups
      .map((g) => {
        const n = counts[g];
        const w = (n / total) * 720;
        const cx = x + w / 2;
        const color = TYPE_COLORS[g] || "#1f3a5f";
        const label = w >= 28 ? `<text x="${cx.toFixed(1)}" y="28" text-anchor="middle" class="sv">${n}</text>` : "";
        const rect = `<rect x="${x.toFixed(1)}" y="0" width="${w.toFixed(1)}" height="44" fill="${color}"><title>${esc(g)} ${n}건</title></rect>${label}`;
        x += w;
        return rect;
      })
      .join("");
    const legend = groups
      .map((g) => {
        const n = counts[g];
        const pct = Math.round((n / total) * 100);
        return `<li><span class="sw" style="background:${TYPE_COLORS[g] || "#1f3a5f"}"></span>${esc(g)} <b>${n}</b>건 <span class="pct">${pct}%</span></li>`;
      })
      .join("");
    const access = INC.filter((x) => x.accessControl);
    const accessNames = access.map((x) => x.org.replace("강남언니(힐링페이퍼) ", "강남언니(힐링페이퍼) ")).join(" · ");
    // Keep original callout wording for the known 14, but use live names.
    const accessLine = access
      .map((x) => {
        if (x.org === "강남언니(힐링페이퍼) 9월 사고") return "강남언니(힐링페이퍼) 9월 사고";
        if (x.org === "강남언니(힐링페이퍼) 7월 사고") return "강남언니(7월 사고)";
        return x.org;
      })
      .join(" · ");
    document.getElementById("types-panel").innerHTML = `
      <h3>주요 사고 ${INC.length}건의 유형별 구성</h3>
      <p class="sub">${esc(SITE.typeChartNote)}</p>
      <svg viewBox="0 0 720 44" role="img" aria-label="주요 사고 ${INC.length}건의 유형별 구성" class="stack">${segs}</svg>
      <ul class="legend">${legend}</ul>
      <div class="callout"><b>접근 통제 허점이 원인으로 적힌 사고 ${access.length}건.</b> 로그인 없이 쓰는 조회 화면이나 API, 인증 우회·누락이 원인으로 기록된 사고예요. ${esc(accessLine)}</div>`;
    void accessNames;
  }

  function renderSupply() {
    const chains = SITE.supplyChains;
    const others = SITE.supplyOthers;
    let y = 48;
    const svgParts = [
      `<defs><marker id="ah" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#9aa3ad"/></marker></defs>`,
      `<text x="110" y="22" text-anchor="middle" class="sh">침해된 공급자</text>`,
      `<text x="425" y="22" text-anchor="middle" class="sh">영향받은 고객사</text>`,
      `<text x="545" y="22" class="sh">알려진 규모</text>`,
    ];
    chains.forEach((chain) => {
      const n = chain.customers.length;
      const blockH = Math.max(52, n * 66 - 14);
      const providerY = y + (blockH - 52) / 2;
      svgParts.push(
        `<rect x="20" y="${providerY.toFixed(1)}" width="180" height="52" rx="8" fill="#1f3a5f" stroke="#1f3a5f" stroke-width="1.5"/>` +
          `<text x="110.0" y="${(providerY + 23).toFixed(1)}" text-anchor="middle" class="dn" fill="#fff">${esc(chain.provider)}</text>` +
          `<text x="110.0" y="${(providerY + 42).toFixed(1)}" text-anchor="middle" class="ds" fill="#fff">${esc(chain.providerNote)}</text>`
      );
      chain.customers.forEach((c, i) => {
        const cy = y + i * 66;
        const mid = cy + 26;
        const py = providerY + 26;
        svgParts.push(
          `<path d="M200,${py.toFixed(1)} C265.0,${py.toFixed(1)} 265.0,${mid.toFixed(1)} 330,${mid.toFixed(1)}" fill="none" stroke="#9aa3ad" stroke-width="2" marker-end="url(#ah)"/>` +
            `<rect x="330" y="${cy}" width="190" height="52" rx="8" fill="#fff4e8" stroke="#e07a1f" stroke-width="1.5"/>` +
            `<text x="425.0" y="${(cy + 31).toFixed(1)}" text-anchor="middle" class="dn" fill="#1d1d1d">${esc(c.name)}</text>` +
            `<text x="545" y="${(cy + 31).toFixed(1)}" class="dv">${esc(c.scale)}</text>`
        );
      });
      y += blockH + 36;
    });
    const lineY = y - 10;
    svgParts.push(`<line x1="20" x2="740" y1="${lineY}" y2="${lineY}" stroke="#e3e6ea"/>`);
    svgParts.push(`<text x="20" y="${lineY + 26}" class="sh">그 밖의 위탁·공급망 사고</text>`);
    others.forEach((o, i) => {
      const col = i % 3;
      const row = Math.floor(i / 3);
      const cx = 26 + col * 245;
      const cy = lineY + 38 + row * 42;
      svgParts.push(
        `<circle cx="${cx}" cy="${cy}" r="4" fill="#e07a1f"/>` +
          `<text x="${cx + 12}" y="${cy + 4}" class="dn2">${esc(o.name)}</text>` +
          `<text x="${cx + 12}" y="${cy + 21}" class="ds2">${esc(o.detail)}</text>`
      );
    });
    const rows = Math.ceil(others.length / 3);
    const svgH = lineY + 38 + rows * 42 + 16;
    const mobileChains = chains
      .map(
        (chain) =>
          `<div class="chain"><span class="from">${esc(chain.provider)}<small>${esc(chain.providerNote)}</small></span><div class="to">${chain.customers
            .map((c) => `<div>${esc(c.name)}<span>${esc(c.scale)}</span></div>`)
            .join("")}</div></div>`
      )
      .join("");
    const mobileOthers = others.map((o) => `<li>${esc(o.mobile || o.name + " · " + o.detail)}</li>`).join("");
    const callouts = SITE.supplyCallouts
      .map((c) => `<div class="callout" style="margin-top:12px">${c.html}</div>`)
      .join("");
    document.getElementById("supply-panel").innerHTML = `
      <h3>한 공급자가 뚫리면 여러 고객사로 번져요</h3>
      <p class="sub">${esc(fillTemplate(SITE.supplyIntro, vars()))}</p>
      <svg viewBox="0 0 760 ${svgH}" role="img" aria-label="공급망 침해 경로: NHN클라우드에서 페이코와 기아샵, LG CNS에서 투썸플레이스, 보안 솔루션 업체에서 토스, 그 밖의 위탁사 사고" class="supply">${svgParts.join("")}</svg>
      <div class="supply-m">${mobileChains}<h4>그 밖의 위탁·공급망 사고</h4><ul>${mobileOthers}</ul></div>`;
    document.getElementById("supply-callouts").innerHTML = callouts;
  }

  function renderTimeline() {
    const today = todayKst();
    const items = SITE.timeline.map((t) => timelineView(t, today)).sort((a, b) => a.date.localeCompare(b.date));
    const rows = [];
    let insertedToday = false;
    items.forEach((item) => {
      if (!insertedToday && item.date > today) {
        rows.push({ today: true });
        insertedToday = true;
      }
      rows.push(item);
    });
    if (!insertedToday) rows.push({ today: true });

    const startY = 46;
    const step = 58;
    const height = 52 + rows.length * step;
    const axisBottom = height - 52;
    let y = startY;
    const parts = [
      `<line x1="250" x2="250" y1="30" y2="${axisBottom}" stroke="#c9ced6" stroke-width="3"/>`,
    ];
    const list = [];
    rows.forEach((row) => {
      if (row.today) {
        const ly = y + 3;
        const [yy, mm, dd] = today.split("-");
        parts.push(
          `<line x1="40" x2="970" y1="${ly}" y2="${ly}" stroke="#1f3a5f" stroke-dasharray="6 5" stroke-width="1.5"/>` +
            `<rect x="850" y="${ly - 24}" width="120" height="22" rx="11" fill="#1f3a5f"/>` +
            `<text x="910" y="${ly - 8}" text-anchor="middle" class="todayb">오늘 ${Number(mm)}/${Number(dd)}</text>`
        );
        y += step;
        return;
      }
      const color = TIMELINE_COLORS[row.kind] || "#8a8f98";
      const [yy, mm, dd] = row.date.split("-");
      const dateLabel = `${yy.slice(2)}.${mm}.${dd}`;
      parts.push(
        `<text x="216" y="${y + 6}" text-anchor="end" class="td">${dateLabel}</text>` +
          `<circle cx="250" cy="${y}" r="10" fill="${color}" stroke="#fff" stroke-width="3"/>` +
          `<text x="282" y="${y - 3}" class="to">${esc(row.name)}</text>` +
          `<text x="282" y="${y + 18}" class="tw">${esc(row.what)}</text>` +
          `<text x="970" y="${y + 6}" text-anchor="end" class="ts" fill="${color}">${esc(row.statusLabel)}</text>`
      );
      list.push(
        `<li><span class="dot" style="background:${color}"></span><b>${yy}/${mm}/${dd}</b> ${esc(row.name)} · ${esc(row.what)}</li>`
      );
      y += step;
    });
    document.getElementById("timeline-panel").innerHTML = `
      <h3>신청·등록 마감과 지급 일정</h3>
      <p class="sub">날짜는 연.월.일이에요. 아직 신청하거나 등록할 수 있는 기한은 빨간색으로 표시했어요.</p>
      <svg viewBox="0 0 1000 ${height}" role="img" aria-label="보상 프로그램 기한 타임라인" class="tl">${parts.join("")}</svg>
      <ul class="tl-list">${list.join("")}</ul>
      <div class="tl-legend"><span><i style="background:#c8102e"></i>신청·등록 가능 또는 혜택 기간</span><span><i style="background:#d4a017"></i>지급 예정</span><span><i style="background:#2a9d8f"></i>지급 완료</span><span><i style="background:#8a8f98"></i>마감</span></div>`;
  }

  function fillFilters() {
    const months = [...new Set(INC.map((x) => monthKey(x.date)))].sort();
    const monthSel = document.getElementById("f-month");
    monthSel.innerHTML =
      `<option value="전체">전체 기간</option>` +
      months.map((m) => `<option value="${esc(m)}">${esc(monthLabel(m))}</option>`).join("");
    const types = [...new Set([...FILTER_TYPES, ...INC.map((x) => x.type)])];
    const typeSel = document.getElementById("f-type");
    typeSel.innerHTML =
      `<option value="전체">전체 유형</option>` +
      types.map((t) => `<option value="${esc(t)}">${esc(t)}</option>`).join("");
  }

  function renderTable() {
    const q = state.q.trim().toLowerCase();
    let rows = INC.filter(
      (x) =>
        (state.month === "전체" || monthKey(x.date) === state.month) &&
        (state.type === "전체" || x.type === state.type) &&
        (!state.comp || x.compKind === "발표") &&
        (!q || (x.org + " " + x.sector + " " + x.cause + " " + x.comp).toLowerCase().includes(q))
    );
    rows = rows.slice();
    if (state.sort === "최신") rows.sort((a, b) => b.date.localeCompare(a.date) || a.org.localeCompare(b.org, "ko"));
    if (state.sort === "오래된") rows.sort((a, b) => a.date.localeCompare(b.date) || a.org.localeCompare(b.org, "ko"));
    if (state.sort === "규모") rows.sort((a, b) => (b.size == null ? -1 : b.size) - (a.size == null ? -1 : a.size));
    let head, body;
    const d0 = (x) => '<td class="d">' + tableDate(x.date) + "</td><td class=\"org\">" + esc(x.org) + "</td>";
    if (state.view === "개요") {
      head = ["공개일", "기업·기관", "업종", "유형", "피해 규모", "출처"];
      body = rows.map(
        (x) =>
          "<tr>" +
          d0(x) +
          "<td>" +
          esc(x.sector) +
          "</td><td><span class=\"tag " +
          tagClass(x.type) +
          '">' +
          esc(x.type) +
          "</span></td><td>" +
          esc(x.scale) +
          "</td><td>" +
          srcLink(x) +
          "</td></tr>"
      );
    } else if (state.view === "원인") {
      head = ["공개일", "기업·기관", "원인", "후속조치", "출처"];
      body = rows.map(
        (x) =>
          "<tr>" + d0(x) + "<td>" + esc(x.cause) + "</td><td>" + esc(x.follow) + "</td><td>" + srcLink(x) + "</td></tr>"
      );
    } else {
      head = ["공개일", "기업·기관", "피해 규모", "보상 프로그램", "출처"];
      body = rows.map(
        (x) =>
          "<tr>" + d0(x) + "<td>" + esc(x.scale) + "</td><td>" + esc(x.comp) + "</td><td>" + srcLink(x) + "</td></tr>"
      );
    }
    document.getElementById("thead").innerHTML = "<tr>" + head.map((h) => "<th>" + h + "</th>").join("") + "</tr>";
    document.getElementById("tbody").innerHTML = body.length
      ? body.join("")
      : '<tr><td colspan="6">조건에 맞는 사고가 없어요.</td></tr>';
    document.getElementById("count").textContent = rows.length + "건 표시 중 (전체 " + INC.length + "건)";
    document.getElementById("table-intro").textContent = fillTemplate(SITE.tableIntro, vars());
  }

  function renderClaims() {
    const today = todayKst();
    const cards = PROGRAMS.map((raw) => {
      const p = programView(raw, today);
      const showExpiredMark = p.expired && p.status !== "closed" && p.status !== "done";
      const badgeClass = showExpiredMark ? "expired" : p.viewStatus;
      const links = (p.links || [])
        .filter((lnk) => !(showExpiredMark && lnk.claim))
        .map((lnk) => {
          const ev = lnk.claim
            ? window.BoanAnalytics.eventName(["보상신청", p.name, lnk.label])
            : window.BoanAnalytics.eventName(["보상안내", p.name, lnk.label]);
          return `<a class="btn ${esc(lnk.kind)}" href="${esc(lnk.href)}" target="_blank" rel="noopener noreferrer"${gcAttr(ev, ev)}>${esc(lnk.label)} <span aria-hidden="true">↗</span></a>`;
        })
        .join("");
      const nolink = p.nolink
        ? `<span class="nolink">${esc(showExpiredMark ? "기한 지남" : p.nolink)}</span>`
        : showExpiredMark
          ? `<span class="nolink">기한 지남</span>`
          : "";
      const note = p.note ? `<p class="note">${esc(p.note)}</p>` : "";
      const deadline = showExpiredMark ? `${esc(p.deadlineText)} · 기한이 지났어요` : esc(p.deadlineText);
      return `<article class="ccard" data-status="${esc(p.viewStatus)}" data-expired="${p.expired ? "true" : "false"}"><header><h3>${esc(p.name)}</h3><span class="badge ${esc(badgeClass)}">${esc(p.viewBadge)}</span></header><dl><dt>보상 내용</dt><dd>${esc(p.benefit)}</dd><dt>받는 방법</dt><dd>${esc(p.how)}</dd><dt>기한</dt><dd class="dl">${deadline}</dd></dl><div class="btns">${nolink}${links}</div>${note}</article>`;
    }).join("");
    document.getElementById("cards").innerHTML = cards;
  }

  function renderOfficial() {
    document.getElementById("ogrid").innerHTML = SITE.official
      .map((o) => {
        const ev = window.BoanAnalytics.eventName(["공식사이트", o.title]);
        return `<a class="ocard" href="${esc(o.href)}" target="_blank" rel="noopener noreferrer"${gcAttr(ev, ev)}><span class="osite">${esc(o.site)}</span><b>${esc(o.title)} <span aria-hidden="true">↗</span></b><span class="odesc">${esc(o.desc)}</span><span class="ourl">${esc(o.urlLabel)}</span></a>`;
      })
      .join("");
  }

  function renderSources() {
    document.getElementById("sources-intro").innerHTML = SITE.sourcesIntro.map((p) => `<p class="small">${esc(p)}</p>`).join("");
    document.getElementById("sgrid").innerHTML = SITE.sources
      .map((s) => {
        const ev = window.BoanAnalytics.eventName(["뉴스", s.title]);
        return `<a class="scard" href="${esc(s.href)}" target="_blank" rel="noopener noreferrer"${gcAttr(ev, ev)}><b>${esc(s.title)}</b><span>${esc(s.meta)}</span></a>`;
      })
      .join("");
    document.getElementById("footer-text").textContent = SITE.footer + " 마지막 업데이트 " + formatKstStamp(SITE.lastUpdated) + ".";
  }

  function bindUi() {
    document.querySelectorAll(".seg button").forEach((b) =>
      b.addEventListener("click", () => {
        state.view = b.dataset.view;
        document.querySelectorAll(".seg button").forEach((o) => o.setAttribute("aria-pressed", o === b ? "true" : "false"));
        renderTable();
      })
    );
    ["month", "type", "sort"].forEach((k) =>
      document.getElementById("f-" + k).addEventListener("change", (e) => {
        state[k] = e.target.value;
        renderTable();
      })
    );
    document.getElementById("f-q").addEventListener("input", (e) => {
      state.q = e.target.value;
      renderTable();
    });
    document.getElementById("f-comp").addEventListener("change", (e) => {
      state.comp = e.target.checked;
      renderTable();
    });
    window.addEventListener("beforeprint", () => {
      window.__saved = Object.assign({}, state);
      state.month = "전체";
      state.type = "전체";
      state.q = "";
      state.comp = false;
      renderTable();
    });
    window.addEventListener("afterprint", () => {
      if (window.__saved) {
        Object.assign(state, window.__saved);
        renderTable();
      }
    });
    const cta = document.getElementById("mast-cta");
    const ev = window.BoanAnalytics.eventName(["보상신청", "헤더"]);
    cta.setAttribute("data-gc-event", ev);
    cta.setAttribute("data-gc-title", ev);
    document.getElementById("week-panel").addEventListener("click", (e) => {
      const btn = e.target.closest("#week-more");
      if (!btn) return;
      const rest = document.getElementById("week-rest");
      if (!rest) return;
      const open = rest.hidden;
      rest.hidden = !open;
      btn.setAttribute("aria-expanded", open ? "true" : "false");
      btn.textContent = open ? "접기" : `나머지 ${rest.querySelectorAll(".wcard").length}건 보기`;
    });
    window.addEventListener("beforeprint", () => {
      const rest = document.getElementById("week-rest");
      const btn = document.getElementById("week-more");
      if (rest) rest.hidden = false;
      if (btn) btn.hidden = true;
    });
    window.addEventListener("afterprint", () => {
      const rest = document.getElementById("week-rest");
      const btn = document.getElementById("week-more");
      if (rest && btn && btn.getAttribute("aria-expanded") !== "true") rest.hidden = true;
      if (btn) btn.hidden = false;
    });
  }

  function isReloadNavigation() {
    if (window.__BOAN_RELOAD__) return true;
    const nav = performance.getEntriesByType && performance.getEntriesByType("navigation")[0];
    if (nav) return nav.type === "reload";
    return Boolean(performance.navigation && performance.navigation.type === 1);
  }

  function withInstantScroll(fn) {
    const html = document.documentElement;
    const prev = html.style.scrollBehavior;
    html.style.scrollBehavior = "auto";
    fn();
    html.style.scrollBehavior = prev;
  }

  function settleInitialScroll() {
    if (isReloadNavigation()) {
      if ("scrollRestoration" in history) history.scrollRestoration = "manual";
      withInstantScroll(() => window.scrollTo(0, 0));
      return;
    }
    const hash = location.hash;
    if (!hash || hash === "#") return;
    let id = hash.slice(1);
    try {
      id = decodeURIComponent(id);
    } catch (e) {}
    const el = document.getElementById(id);
    if (!el) return;
    withInstantScroll(() => el.scrollIntoView({ block: "start" }));
  }

  function renderAll() {
    renderHeader();
    renderKpis();
    renderMonthly();
    renderPrivacy();
    renderWeek();
    renderScale();
    renderTypes();
    renderSupply();
    renderTimeline();
    fillFilters();
    renderTable();
    renderClaims();
    renderOfficial();
    renderSources();
  }

  async function boot() {
    const [site, incidents, compensation] = await Promise.all([
      fetch("data/site.json").then((r) => r.json()),
      fetch("data/incidents.json").then((r) => r.json()),
      fetch("data/compensation.json").then((r) => r.json()),
    ]);
    SITE = site;
    INC = incidents;
    PROGRAMS = compensation;
    window.__BOAN__ = { site: SITE, incidents: INC, compensation: PROGRAMS, state, renderAll, renderTable, renderWeek, todayKst, weekWindow, weekIncidents };
    bindUi();
    renderAll();
    settleInitialScroll();
    requestAnimationFrame(() => {
      settleInitialScroll();
      requestAnimationFrame(settleInitialScroll);
    });
    window.BoanAnalytics.bindClicks(document);
    window.BoanAnalytics.loadCounter();
    document.querySelectorAll("#supply-callouts a, #todo a").forEach((a) => {
      if (a.hasAttribute("data-gc-event")) return;
      const title = a.getAttribute("data-news") || a.textContent.trim();
      const ev = window.BoanAnalytics.eventName(["뉴스", title]);
      a.setAttribute("data-gc-event", ev);
      a.setAttribute("data-gc-title", ev);
    });
  }

  boot().catch((err) => {
    console.error(err);
    const el = document.getElementById("boot-error");
    if (el) el.hidden = false;
  });
})();
