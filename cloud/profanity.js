// 울산 드라이브 · 욕설·비속어 거르기 (채팅과 캐릭터 이름). 띄어쓰기·특수문자·숫자를 끼워 넣어도 걸리도록 정규화한 뒤 검사한다.
const WORDS = [
  '시발', '씨발', '씨빨', '시빨', '씨바', '시바', '쓰발', '쓰바', 'ㅅㅂ', 'ㅆㅂ', 'ㅅㅃ', 'ㅆㅃ', '싸발', '십새', '십쌔', '씹', '씨팔', '시팔', '18놈', '18년',
  '병신', '븅신', '빙신', '병싄', 'ㅂㅅ', 'ㅄ', '등신',
  '개새', '개색', '개세', '개쉐', '개쌔', '개씨', '개년', '개놈', '개같', '개좆', '개지랄', '개또라이', 'ㄱㅅㄲ',
  '새끼', '쌔끼', '새기', '섀끼', 'ㅅㄲ', '느금', '니미', '니애미', '니에미', '느그애미', '애미', '애비', '엠창', '앰창', '니엄마', '느개비',
  '좆', '존나', '졸라', '존니', 'ㅈㄴ', 'ㅈㄹ', '지랄', '염병', '옘병', '썅', '쌍놈', '쌍년', '상놈', '상년',
  '미친놈', '미친년', '미친새', '미친개', '미친x', 'ㅁㅊ', '또라이', '돌아이', '꺼져', '닥쳐', '닥치', '죽어', '뒤져', '뒈져', '디져',
  '창녀', '걸레년', '보지', '자지', '보짓', '자짓', '섹스', '쎅스', '야동', '강간', '성폭', '딸딸이', '자위',
  '한남', '김치녀', '된장녀', '틀딱', '급식충', '맘충', '한남충', '페미년', '장애인새', '찐따', '병자', '정신병자',
  'fuck', 'fuk', 'fck', 'shit', 'bitch', 'asshole', 'bastard', 'dick', 'pussy', 'cunt', 'nigger', 'nigga', 'motherfucker', 'wtf', 'stfu',
];
const LEET = { '0': 'o', '1': 'i', '3': 'e', '4': 'a', '5': 's', '7': 't', '@': 'a', '$': 's' };
function norm(s) {
  s = String(s || '').normalize('NFC').toLowerCase();
  const latin = s.replace(/[013457@$]/g, c => LEET[c]);
  // drop everything that is not a Korean letter/jamo or latin letter (spaces, dots, emoji, digits...)
  const keep = t => t.replace(/[^가-힣ㄱ-ㅎㅏ-ㅣa-z18]/g, '');
  const ok = t => t.replace(/시발점|시발역|시발택시|개새우|씹어|새끼손가락|새끼발가락|미친듯이|병신년|자지러|보지도|보지마|보지않|보지못|죽어도|닥치는대로/g, '');   // harmless words that contain a bad one
  return [ok(keep(s)), ok(keep(latin).replace(/[18]/g, '')), ok(keep(s).replace(/[18]/g, ''))];
}
export function hasBad(text) {
  const v = norm(text);
  return WORDS.some(w => v.some(t => t.includes(w)));
}
