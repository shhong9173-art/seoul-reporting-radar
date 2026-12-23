// 베트남어·인도네시아어 무역구제 소식 줄 낱말 풀이(11-21 기자 "다음 업데이트 계속 진행해").
// 베트남 TRAV·인도네시아 KADI 목록 감시는 그 나라 말 제목을 그대로 보여 줬다 — 11-16 'thép mạ … Trung Quốc và Hàn Quốc'(한국·중국산 도금강판
// 반덤핑 범위 재심 신청 접수)가 무엇인지 줄만 봐서는 알 수 없었다. 번역이 아니라 아는 낱말만 짚는다(문장 뜻·누가 거는 조치인지는 원문).

const VI = [
  // 절차(앞에서부터 — 구체적인 것 먼저)
  [/rà soát phạm vi/i, '범위 재심(대상 품목 범위)'], [/rà soát cuối kỳ/i, '일몰(종료) 재심'], [/rà soát hành chính|rà soát lần/i, '행정 재심'],
  [/chống lẩn tránh/i, '우회 방지'], [/khởi xướng/i, '조사 개시'], [/kết luận sơ bộ/i, '예비 판정'], [/tạm thời/i, '잠정'],
  [/kết luận cuối cùng/i, '최종 판정'], [/chính thức/i, '확정(정식)'], [/gia hạn/i, '기한 연장'], [/chấm dứt|kết thúc/i, '종료'],
  [/tiếp nhận[^.]{0,40}hồ sơ/i, '신청서 접수'], [/bản câu hỏi|bảng câu hỏi/i, '질문서'], [/tham vấn công khai|phiên tham vấn/i, '공개 협의(공청회)'],
  [/miễn trừ/i, '적용 면제'], [/rà soát/i, '재심'],
  [/chống bán phá giá/i, '반덤핑'], [/chống trợ cấp/i, '상계관세'], [/tự vệ/i, '세이프가드'],
  // 품목
  [/thép mạ màu|tôn màu/i, '컬러강판'], [/thép mạ/i, '도금강판'], [/thép cán nguội/i, '냉연강판'], [/thép cán nóng/i, '열연강판'],
  [/thép không gỉ/i, '스테인리스강'], [/cáp thép/i, '강연선(강선 케이블)'], [/thép hình/i, '형강'], [/thép/i, '철강'],
  [/nhôm/i, '알루미늄'], [/sợi/i, '섬유'], [/phân bón/i, '비료'],
  // 나라
  [/hàn quốc/i, '한국'], [/trung quốc|trung hoa/i, '중국'], [/đài loan/i, '대만'], [/nhật bản/i, '일본'], [/ấn độ/i, '인도'],
  [/thái lan/i, '태국'], [/malaysia/i, '말레이시아'], [/indonesia/i, '인도네시아'], [/hoa kỳ/i, '미국'],
];
const ID = [
  [/dimulainya penyelidikan|inisiasi|pemberitahuan penyelidikan/i, '조사 개시'], [/peninjauan kembali|\breview\b/i, '재심'],
  [/laporan akhir/i, '최종 보고서'], [/sementara/i, '잠정'], [/perpanjangan/i, '연장'], [/dengar pendapat/i, '공청회'],
  [/penghentian|dihentikan/i, '종료'], [/bea masuk anti ?dumping|\bBMAD\b|anti ?dumping/i, '반덤핑'], [/imbalan|subsidi/i, '상계관세'],
  [/tindakan pengamanan|safeguard|\bBMTP\b/i, '세이프가드'],
  [/canai panas/i, '열연'], [/canai dingin/i, '냉연'], [/lapis seng|galvan/i, '아연도금'], [/tahan karat|stainless/i, '스테인리스'], [/baja/i, '철강'],
  [/korea/i, '한국'], [/tiongkok|china/i, '중국'], [/taiwan/i, '대만'], [/jepang/i, '일본'],
];
// 태국어(11-21): 태국 무역구제과 사건 쪽의 상태·가장 최근 공고·단계 이름이 태국어 그대로였다(11-06 AD1009 스테인리스 '판단 근거 사실 공개'
// 단계가 의견 마감 11-23인데 줄만 봐서는 무엇인지 몰랐다). 품목 이름은 이미 한국어(productKo)라 절차 낱말 위주.
const TH = [
  [/ทบทวนการเรียกเก็บอากร\S{0,40}ต่/, '일몰 재심(관세 계속 부과 여부)'], [/เปิดการทบทวน/, '재심 개시'], [/อยู่ระหว่างการทบทวน|ในระหว่าง(?:การ)?ทบทวน/, '재심 진행 중'],
  [/เปิดการไต่สวน/, '조사 개시'], [/ผลการไต่สวนขั้นต้น|ขั้นต้น/, '예비 판정'], [/ขั้นสุดท้าย/, '최종 판정'],
  [/รายละเอียดข้อมูลและข้อเท็จจริง/, '판단 근거 사실 공개(필수 사실)'], [/ร่างผล/, '결과 초안'],
  [/เรียกหลักประกัน/, '담보(관세 납부 보증) 요구'], [/ยุติ/, '종료'], [/ใช้มาตรการ/, '조치 시행 중'],
  [/ประกาศกรมการค้าต่างประเทศ/, '외국무역국(DFT) 공고'], [/คณะกรรมการพิจารณาการทุ่มตลาดและการอุดหนุน|คณะกรรมการ\s*ทตอ/, '반덤핑·보조금 심의위원회 공고'],
  [/อากรตอบโต้การอุดหนุน/, '상계관세'], [/อากรตอบโต้การทุ่มตลาด|การทุ่มตลาด/, '반덤핑'], [/มาตรการปกป้อง/, '세이프가드'],
  [/ทบทวน/, '재심'],
  [/เกาหลี/, '한국'], [/จีน/, '중국'], [/ญี่ปุ่น/, '일본'], [/ไต้หวัน/, '대만'], [/เวียดนาม/, '베트남'],
];
// 튀르키예어(11-21): 관보 무역구제 고시(tr-rg)는 제목에 나라·품목이 없고 본문 대목만 튀르키예어로 보인다
const TR = [
  [/Haks[ıi]z\s+Rekabetin\s+[ÖO]nlenmesi/i, '무역구제(불공정 수입 방지) 고시'], [/Korunma\s+[ÖO]nlem/i, '세이프가드'],
  [/s[üu]resinin\s+sona\s+ermesi|nihai\s+g[öo]zden\s+ge[çc]irme/i, '일몰(종료) 재심'], [/g[öo]zden\s+ge[çc]irme/i, '재심'],
  [/soru[şs]turma\s+a[çc][ıi]lmas/i, '조사 개시'], [/ge[çc]ici/i, '잠정'], [/nihai/i, '최종'], [/[öo]nlem/i, '조치'],
  [/dampinge\s+kar[şs][ıi]\s+vergi/i, '반덤핑 관세'], [/damping/i, '덤핑'], [/s[üu]bvansiyon|telafi\s+edici/i, '보조금(상계관세)'],
  [/s[ıi]cak\s+haddelenmi[şs]/i, '열연'], [/so[ğg]uk\s+haddelenmi[şs]/i, '냉연'], [/paslanmaz/i, '스테인리스'], [/galvaniz|kapl[ıi]/i, '도금'],
  [/yass[ıi]/i, '판재'], [/[çc]elik/i, '철강'], [/polietilen\s+tereftalat|\bPET\b/i, 'PET'], [/polivinil\s+kl[oö]r[üu]r|\bPVC\b/i, 'PVC'],
  [/lastik/i, '타이어'], [/kablo/i, '케이블'], [/polyester/i, '폴리에스터'], [/men[şs]e(?:li|yli)/i, '원산지(~산)'],
  [/Kore/i, '한국'], [/[ÇC]in\s+Halk/i, '중국'], [/Hindistan/i, '인도'], [/Endonezya/i, '인도네시아'], [/Vietnam/i, '베트남'],
  [/Tayland/i, '태국'], [/Malezya/i, '말레이시아'], [/Tayvan/i, '대만'], [/Japonya/i, '일본'],
];
// EU 기업결합 사전 신고 본문(영어, 11-21 #958): 거래 문장·사업 내용을 원문 그대로 붙였다 — 거래 형태 낱말만 짚는다('Merger Regulation'은 모든 공고에 있어 뺀다)
const EUM = [
  [/joint control/i, '공동 지배(합작)'], [/sole control/i, '단독 지배(인수)'],
  [/newly created (?:company|undertaking|joint venture)|constituting a joint venture|\bJV\b/i, '신설 합작사'],
  [/purchase of shares|acquisition of shares/i, '지분 매입'], [/purchase of assets|acquisition of assets/i, '자산 매입'],
  [/\bmerger\b(?!\s+Regulation)/i, '합병'], [/by contract|by other means/i, '계약 등 다른 방식'],
  [/does not have any business|no (?:current )?business (?:activities|operations)|not (?:currently )?active/i, '현재 사업 없음(신설·휴면 법인)'],
  [/simplified procedure/i, '간이 절차(통상 신고 뒤 25영업일 안 결정)'],
  [/Republic of Korea|\bKorea\b/, '한국'], [/\bIndia\b/, '인도'], [/\bChina\b/, '중국'], [/\bJapan\b/, '일본'], [/United States|\(US\)/, '미국'],
  [/\bGermany\b/, '독일'], [/\bFrance\b/, '프랑스'], [/\bItaly\b/, '이탈리아'], [/\bSpain\b/, '스페인'], [/\bNetherlands\b/, '네덜란드'],
  [/\bPoland\b/, '폴란드'], [/\bHungary\b/, '헝가리'], [/Czech/, '체코'], [/United Kingdom|\(UK\)/, '영국'], [/Indonesia/, '인도네시아'],
  [/Viet ?Nam/i, '베트남'], [/\bMexico\b/, '멕시코'],
];
// 대만 관무서(財政部關務署) 반덤핑 표 — 정체자 낱말. 날짜는 민국 연도(115.9.15 = 2026-09-15)
const TW = [
  [/不進行調查/, '조사 안 함'], [/進行調查|展開調查/, '조사 개시'],
  [/延長.{0,8}初步(?:調查)?認定期/, '예비 판정 기한 연장'], [/延長.{0,8}最後(?:調查)?認定期/, '최종 판정 기한 연장'],
  [/初步(?:調查)?認定(?!期)/, '덤핑 예비 판정'], [/最後(?:調查)?認定(?!期)|完成傾銷調查認定/, '덤핑 최종 판정'], [/產業損害/, '산업 피해 조사(경제부)'],
  [/延長(?!.{0,8}認定期)/, '기한 연장'],
  // 12-07: '自114.7.3至119.7.2課徵反傾銷稅' — 기간을 적은 부과 고시(확정 조치). 臨時課徵·繼續課徵는 날짜와 課徵 사이에 낱말이 끼어 여기에 안 걸린다
  [/自[\d.]+至[\d.]+課徵/, '관세 부과(기간 명시)'],
  [/臨時課徵/, '잠정 부과'], [/繼續課徵/, '부과 연장'], [/落日調查|屆滿5年/, '일몰 재심'], [/起落日|停止課徵/, '부과 종료'],
  [/不接受.{0,10}具結/, '가격 약속 거부'], [/不課徵/, '부과 안 함'], [/暫停.{0,8}課徵/, '부과 유예'], [/期中調查/, '중간 재심'],
  [/傾銷問卷/, '덤핑 질의서'], [/反傾銷稅/, '반덤핑 관세'], [/平衡稅/, '상계관세'], [/稅率/, '세율'],
  [/電磁鋼品/, '전기강판'], [/不銹鋼/, '스테인리스'], [/鍍鋅|鋅合金/, '아연도금'], [/冷軋/, '냉연'], [/熱軋/, '열연'], [/碳鋼鋼板/, '탄소강 강판'],
  [/鋁箔/, '알루미늄박'], [/聚醯胺薄膜/, '폴리아미드 필름'], [/己內醯胺/, '카프로락탐'], [/平板玻璃/, '판유리'], [/水泥/, '시멘트'],
  [/韓國|南韓/, '한국'], [/中國大陸/, '중국'], [/越南/, '베트남'], [/印尼/, '인도네시아'], [/印度/, '인도'], [/馬來西亞/, '말레이시아'],
  [/泰國/, '태국'], [/巴西/, '브라질'], [/烏克蘭/, '우크라이나'],
];
// 멕시코 관보(DOF) 제목 — 'cuotas compensatorias'는 멕시코 법에서 반덤핑·상계 관세를 함께 이르는 말
const ES = [
  [/examen de vigencia/i, '일몰(효력) 재심'], [/elusi[oó]n/i, '우회 조사'], [/revisi[oó]n/i, '재심'], [/declara el inicio|resoluci[oó]n de inicio|se acepta la solicitud/i, '조사 개시'],
  [/preliminar/i, '예비 판정'], [/resoluci[oó]n final/i, '최종 판정'], [/conclu(?:ye|si[oó]n)/i, '종결'], [/cuotas? compensatorias?/i, '반덤핑·상계 관세(멕시코 용어)'],
  [/antidumping|discriminaci[oó]n de precios/i, '반덤핑'], [/subvenci/i, '보조금'], [/salvaguarda/i, '세이프가드'],
  [/Impuestos Generales de Importaci/i, '일반수입세 관세표(LIGIE) 개정 고시'], [/arancel/i, '관세율'], [/cupo/i, '할당(쿼터)'],
  [/recubiert/i, '도금 강판'], [/rolad[ao] en fr[ií]o/i, '냉연'], [/rolad[ao] en caliente/i, '열연'], [/inoxidable/i, '스테인리스'], [/tuber[ií]a|tubos?\b/i, '강관'],
  [/placa/i, '후판'], [/alambr[oó]n/i, '선재'], [/acero/i, '철강'], [/veh[ií]culos?|autom[oó]vil/i, '자동차'], [/neum[aá]tic|llantas?\b/i, '타이어'],
  [/Corea/i, '한국'], [/China/i, '중국'], [/Jap[oó]n/i, '일본'], [/Vietnam/i, '베트남'], [/Estados Unidos/i, '미국'], [/Taip[eé]i|Taiw[aá]n/i, '대만'],
];
// 브라질 경제부(MDIC·DECOM) 무역구제 조사 목록 — 품목 · 조사 종류 · 원산지 · 담당 과
const PT = [
  [/revis[aã]o/i, '재심'], [/circunven/i, '우회 조사'], [/interesse p[uú]blico/i, '공익 평가'], [/dumping/i, '반덤핑'], [/subs[ií]dios?/i, '상계관세(보조금)'],
  [/salvaguarda/i, '세이프가드'], [/pneus de carga/i, '화물차·버스 타이어'], [/pneus?\b(?! de carga)/i, '타이어'], [/plastificante/i, '가소제'],
  [/laminad[oa]s? a frio/i, '냉연'], [/laminad[oa]s? a quente/i, '열연'], [/inoxid[aá]ve/i, '스테인리스'], [/\ba[cç]os?\b/i, '철강'], [/resinas?\b/i, '수지'],
  [/Coreia/i, '한국'], [/China/i, '중국'], [/Jap[aã]o/i, '일본'], [/Tail[aâ]ndia/i, '태국'], [/Taiwan|Taip[eé]/i, '대만'], [/[ÍI]ndia\b/i, '인도'],
  [/Vietn[aã]/i, '베트남'], [/Estados Unidos/i, '미국'], [/Alemanha/i, '독일'], [/Chile\b/i, '칠레'], [/Col[oô]mbia/i, '콜롬비아'],
];
const LANG = { 'br-decom': ['포르투갈어', PT], 'mx-dof': ['스페인어', ES], 'tw-ad-cases': ['대만 중국어', TW], 'tw-ad-now': ['대만 중국어', TW], 'vn-trav': ['베트남어', VI], 'id-kadi': ['인도네시아어', ID], 'th-trade': ['태국어', TH], 'tr-rg': ['튀르키예어', TR], 'eu-merger': ['영어', EUM] };

// pageId·글 → '베트남어 낱말 풀이: 범위 재심(대상 품목 범위) · 신청서 접수 · 반덤핑 · 도금강판 · 한국 · 중국' (없으면 '')
export function foreignGloss(pageId, text) {
  const lang = LANG[pageId];
  if (!lang) return '';
  const t = String(text ?? '');
  const got = [];
  for (const [rx, ko] of lang[1]) if (rx.test(t) && !got.includes(ko)) got.push(ko);
  // '재심'은 더 구체적인 재심(범위·일몰·행정)이 있으면 뺀다
  const steel = /도금|냉연|열연|스테인리스|강연선|형강|컬러강판/;
  const words = got.filter((w) => !(w === '재심' && got.some((x) => /재심/.test(x) && x !== '재심')) && !(w === '철강' && got.some((x) => steel.test(x)))
    && !(w === '덤핑' && got.includes('반덤핑 관세')));
  // 민국 연도(115.9.15) → 서기. 12-19 밤: 처음 날짜 하나만 풀어 '自115.6.8至120.6.7課徵'(부과 기간)의 끝이 안 보였고,
  // 민국 120년(2031) 이후는 정규식(1[01]x)에 안 걸렸다 — 서로 다른 날짜 3개까지, 민국 100~149년
  if (lang[1] === TW) {
    const seen = [];
    for (const roc of t.matchAll(/(?<![\d.])(1[0-4]\d)\.(\d{1,2})\.(\d{1,2})(?![\d.%])/g)) {
      const iso = `${Number(roc[1]) + 1911}-${roc[2].padStart(2, '0')}-${roc[3].padStart(2, '0')}`;
      if (seen.includes(iso)) continue;
      seen.push(iso);
      words.push(`${roc[0]} = ${iso}(민국 연도)`);
      if (seen.length >= 3) break;
    }
  }
  const note = pageId === 'eu-merger' ? '번역 아님 — 누가 무엇을 얼마에 사는지·지분율은 원문과 회사' : '번역 아님 — 누가 거는 조치인지·문장 뜻은 원문';
  return words.length ? `${lang[0]} 낱말 풀이: ${words.join(' · ')} (${note})` : '';
}

// 대만 관무서 사건 표 줄 끝의 첨부 이름(申請書 公開版·Part1~10·應訴申請表·odt檔案·pdf檔案)은 화면에서 뗀다(12-07 — 사실 줄이 첨부 이름으로 길어졌다).
// 12-12: radar_today에만 쓰이고 trade_remedies 공고 변화의 '잡힌 사실'엔 첨부 이름 30여 개가 그대로 나왔다 — 두 곳이 같이 쓰게 여기로
// 12-22: 호주 TRN 줄의 링크 글자 「[PDF 1.22 MB]」(파일 형식·용량)도 화면에서 뗀다 — 공지 번호와 사건 번호 사이에 끼어 「2026/158 [PDF 1.22 MB] 698 …」으로
// 읽혔다. 줄 id·변화 감지는 원래 글자 그대로(lineText는 화면용)
export const lineText = (e) => {
  const id = String(e?.pageId ?? '');
  const t = String(e?.text ?? '');
  if (/^tw-ad-/.test(id)) return t.replace(/\s+(?:申請書|應訴申請表|附件|Part\s*\d|odt檔案|pdf檔案)[\s\S]*$/, '');
  if (id === 'au-trn') return t.replace(/\s*\[(?:PDF|DOCX?|XLSX?|RTF)\s+[\d.,]+\s*[KMG]?B\]\s*/gi, ' ').trim();
  // 12-24: 인도 DGTR 줄은 표의 구분 칸 글자로 시작해 「Ongoing Investigation Anti-dumping investigation concerning …」처럼
  // 사건 제목 앞에 붙어 읽혔다 — 구분 칸은 우리말 표지로 바꿔 제목과 떼어 적는다(일련번호가 남아 있으면 같이 뗀다)
  if (/^in-dgtr/.test(id)) {
    const m = t.match(/^(?:\d{1,3}\s*[-–—.)]\s+)?(Ongoing Investigations?|Measures? in Force)\s+/i);
    if (m) return `${/^Ongoing/i.test(m[1]) ? '진행 중 조사' : '시행 중 조치'} · ${t.slice(m[0].length)}`;
  }
  return t;
};
