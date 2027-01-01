import {methodNames} from './policy.mjs'
import {gain} from './forecast.mjs'
const p=(v,k=2)=>Number(v.toFixed(k)).toString()
const table=(h,rows)=>[h,h.map(()=>'---'),...rows].map(row=>'| '+row.join(' | ')+' |').join('\n')
const fmt=v=>v.toLocaleString('ko-KR')

export function report({forecast:f,policy:r,sites,current,events}){
  const [none,balance,profile,,q,buy]=r.scores,c=r.scores[r.control]
  const worst=q.by.map((n,i)=>[n-c.by[i],i]).sort((a,b)=>b[0]-a[0])[0]
  const threshold=(profile.misses-balance.misses)/(balance.calls-profile.calls)
  const results=table(['방식','대여 실패','처리율','출동 횟수','옮긴 대수','가정한 손실'],
    r.scores.map((s,i)=>[methodNames[i],s.misses,p(100*(1-s.misses/s.requests),1)+'%',s.calls,s.moved,s.loss]))
  return [
    '# 서울 따릉이 · 출근 시간에 자전거를 언제 옮길까?',
    '**수요예측은 현장 병행 검증을 권고하고 강화학습 자동 배차는 보류한다.** 2026년 대여량 예측과 2018년 재배치 모의 실험은 별개의 평가다. 두 시기를 이어 붙이거나 한쪽의 개선율을 다른 쪽의 성과로 사용하지 않았다.',
    '[재현 방법](../../bike/README.md) · [웹 보고서 원본](../../web/bike.html) · [시간별 예측](predictions.csv) · [출동 기록](dispatch.csv) · [모든 결과와 작업 기록](experiment.json)',
    '## What',
    '마포구와 영등포구 6곳에서 다음 한 시간의 대여 건수를 예측했다. 2026년 5~6월 '+fmt(f.n)+'개 대여소·시간에서 평균 절대오차(MAE)가 '+p(f.ref.mae,3)+'건에서 '+p(f.selected.mae,3)+'건으로 '+p(f.delta,1)+'% 감소했다. '+f.wins+'곳 모두 기준보다 개선됐다.',
    '별도 재배치 실험에서 '+q.requests+'건의 대여 기록을 재생했다. 무이동 '+none.misses+'건, 강화학습 '+q.misses+'건, 검증에서 선택한 '+methodNames[r.control]+' '+c.misses+'건의 모의 대여 실패가 나왔다. 실패는 해당 시각에 가정한 재고로 처리하지 못한 관측 대여다. 실제 고객이 빌리지 못한 건수를 뜻하지 않는다.',
    '## How',
    'Director Lab의 기존 시계열 예측 함수와 검증 기준을 활용했다. Python에서 세 가지 LightGBM 후보를 학습하고 디렉터가 통계 방식 및 혼합 모형과 함께 평가했다. 시간별 자료는 직전 시간까지 수집된다는 가정이다. 2026년 1~3월의 28일 이력 이후를 학습에 쓰고 4월로 선정했다. 4월까지 다시 학습한 뒤 5~6월은 가중치를 고정하고 과거 관측값만 갱신했다.',
    '재배치는 실제 반납 시각이 있는 2018년 4월 자료를 썼다. 1~14일로 정책을 학습하고 15~21일로 선택했다. 22~30일 중 6곳에서 아침 대여 관측이 없는 '+r.omitted.join(', ')+'일은 평가에서 제외했다. '+r.days+'일만 남으므로 운영 효과에 대한 결론은 유보한다.',
    '## Why',
    '예측은 직전 3주 같은 요일·시각 평균에 비해 개선됐지만 더 강한 비교군인 평일·주말 평균(MAE '+p(f.weekday.mae,3)+') 대비 감소폭은 '+p(gain(f.weekday.mae,f.selected.mae),1)+'%다. 이 차이를 위해 모델을 운영할 가치가 있는지는 추가 검증해야 한다.',
    '강화학습은 비교 정책보다 출동을 '+(c.calls-q.calls)+'회 줄였지만 실패가 '+(q.misses-c.misses)+'건 늘었다. 특히 '+sites[worst[1]].name+'에서 '+c.by[worst[1]]+'건이 '+q.by[worst[1]]+'건으로 증가했다. 대여소별 재고가 3대 이하인지로 상태를 단순화하면 큰 대여소의 수요 급증을 늦게 포착할 수 있다. 다음 독립 기간에 재고 소진 예상 시간을 상태에 넣어 이 가설을 검증한다.',
    '## 1. 시간대별 예측 · 2026년 5~6월',
    table(['대여소','1~6월 오전 대여','3주 평균 MAE','평일·주말 MAE','선택 MAE','3주 평균 대비 감소'],
      current.map(([id,name],i)=>[id+' '+name.trim(),fmt(f.totals[i]),p(f.ref.by[i],3),p(f.weekday.by[i],3),p(f.selected.by[i],3),p(f.by[i],1)+'%'])),
    '오전 6시부터 11시 전까지 181일간 총 '+fmt(f.volume)+'건이다. 5,430개 시간 칸 중 원자료에 행이 없는 '+fmt(f.zero)+'칸을 0건으로 처리했다. 각 대여소의 매일 24시간 중 적어도 한 번은 기록이 있다. 휴점이나 전산 누락은 구별되지 않는다. 최종 구간에서 실제 양수 관측 '+fmt(f.positiveN)+'칸만 남기면 MAE는 '+p(f.ref.positive,3)+' → '+p(f.selected.positive,3)+'건이다. 이 분석은 민감도 점검용이다.',
    '최종 기간 대여 '+fmt(f.holdout)+'건. 오전 8시 MAE '+p(f.ref.peak,3)+' → '+p(f.selected.peak,3)+'건. 전체 절대오차 합을 실제 대여 합으로 나눈 WAPE는 '+p(f.ref.wape,1)+'% → '+p(f.selected.wape,1)+'%다. 7일 단위 원형 블록을 두 모형에 똑같이 4,000회 재표집했을 때 MAE 감소율의 중앙 95% 범위는 '+p(f.interval[0],1)+'~'+p(f.interval[1],1)+'%였다. 61일에 조건부인 탐색적 범위다.',
    '### 4월 모델 선택 기록',
    table(['모델','MAE','개선 지점','총괄 판단'],f.trials.map((a,i)=>[a.name,p(a.mae,3),a.wins+'/6',i===0?'기준':i===f.chosen?'선정':a.ok?'통과':'보류'])),
    '기준 대비 MAE 2% 이상 감소, 6곳 중 4곳 이상 개선, 단일 지점 악화 15% 이내를 모두 만족하는 후보 중 MAE가 가장 낮은 사양을 고정했다.',
    '## 2. 재배치 실험 · 2018년 4월',
    '매일 06시 초기 수량은 각 대여소 참고 거치대 수의 50%를 반올림했다. 최대 하루 2회, 한 시간에 한 번, 같은 권역 내에서 최대 3대를 옮겼다. 운송은 10분으로 가정하고 출발지에서 1대 이상 남긴다. 반납 상한과 실제 트럭 위치는 반영하지 않았다. 6곳 사이의 대여가 실패하면 연결된 반납도 취소한다. 외부에서 들어오는 반납은 그대로 유지한다.',
    results,
    '손실은 대여 실패 1건을 1, 출동 한 번을 0.5로 환산한 가정이다. 6대 추가는 각 지점에 1대씩 추가한 가상 비교이며 구매 비용은 포함하지 않았다. 실제 재고·실제 미충족 수요·이동비·매출을 관측하지 못해 원화 비용 절감은 산정하지 않았다.',
    '**조건부 운영 판단**　균등화는 예측 규칙보다 '+(balance.calls-profile.calls)+'회 더 출동해 실패를 '+(profile.misses-balance.misses)+'건 더 줄였다. 출동 한 번의 비용이 추가 대여 한 건의 가치의 '+p(threshold)+'배보다 낮으면 이 표본에서는 균등화가 두 방식 중 유리하다. 두 정책의 사후 비교이며 새 기간에 재검증해야 한다.',
    '### 시작 수량별 실패 건수',
    table(['시작 재고',...methodNames],r.sensitivity.map(s=>[Math.round(s.ratio*100)+'%',...s.scores.map(a=>a.misses)])),
    '### 지점별 실패 건수 · 시작 재고 50%',
    table(['대여소','무이동','균등화','수요예측 규칙','강화학습','6대 추가'],sites.map((s,i)=>[s.name,none.by[i],balance.by[i],profile.by[i],q.by[i],buy.by[i]])),
    '### 정책 선택과 반증',
    '학습 구간에서 '+r.checks+'개 고정 시간표와 출동 페널티 0.25·0.5·1의 Q-learning을 검토했다. 후보당 12,000회씩 같은 14일을 반복 학습했다. 검증 최저 손실의 일반 정책은 '+methodNames[r.control]+'이었다. 최종 평가에서 강화학습은 '+r.wins+'일 우세, '+r.ties+'일 동점이었다. 채택 조건은 총손실 감소, 절반 초과 일수에서 우세, 시작 수량 30·50·70%에서 모두 비교 정책 이하의 손실이다. 최종 결과를 보고 후보를 다시 고르지 않았다.',
    '## 3C4P',
    table(['항목','사업 판단'],[
      ['Customer · 고객','출근 시간에 대여가 필요한 시민과 제한된 출동 인력을 배분하는 권역 운영자다.'],
      ['Company · 역량','대여소별 수요와 가용 재고에 근거한 운영 판단을 한 시간 단위로 검토한다.'],
      ['Competitor · 비교군','요일·시간대 평균, 재고 균등화, 수요예측 규칙, 고정 시간표와 비교했다.'],
      ['Product · 결과물','시간별 예측표와 출동 이력, 조건별 비교 화면을 제공한다.'],
      ['Place · 적용 지점','여의나루역에서 출근 직전 수요와 가용 재고를 우선 점검한다.'],
      ['Price · 비용','차량·인력의 출동 한계비용과 추가 대여 가치의 비율을 실측한다.'],
      ['Promotion · 도입','실제 배차와 병행해 권고만 기록한다. 이후 권역별 교차 실험으로 미충족 수요와 비용을 함께 측정한다.']
    ]),
    '## 자료와 한계',
    '서울시 공공자전거 공개자료를 재가공한 두 공개 저장소의 특정 버전을 사용했다. 서울시에서 원본을 직접 재수집하지 않았다. [입력 출처와 파일 식별값](../../bike/data/sources.json) · [2026년 대여 집계](https://github.com/Jun9u/Seoul-Bike-Demand-2026-TimeSeriesAnalysis/tree/45ea5f29e586ce01b819b364cc59183b577f5321/data) · [2018년 대여·반납](https://github.com/jaes-choi/data_analysis_with_excel/tree/d7f3c8133561a6a258e5760fc462d93e36f91593/data/seoul_bike).',
    '관측 대여량은 잠재 수요의 일부다. 실제 품절 중 포기한 고객은 기록되지 않는다. 2018년 11월 거치대 수를 같은 해 4월의 참고치로 사용했다. 재고와 비용은 가정이며, 현시점 배차 계획에 바로 적용할 수 없다.',
    '## Director Lab 실행 기록',
    '아래는 실행된 규칙 기반 작업자의 이벤트다. 각 역할이 별도 언어 모델을 호출하지 않는다.',
    events.map(e=>e.id+'. **'+e.from+' → '+e.to+'** '+e.text).join('\n')
  ].join('\n\n')+'\n'
}
