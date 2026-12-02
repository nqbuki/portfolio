YOUER_ID ="ここにあなたのURLを入力"
function doGet(e) {
  const ss = SpreadsheetApp.openById(YOUER_ID);
  const data = ss.getSheetByName("data").getDataRange().getValues();

  let ids = [];
  for (let i = 1; i < data.length; i++) {
    if (!ids.includes(data[i][0])) ids.push(data[i][0]);
  }

  const selectedId = e.parameter.id || "";
  if (selectedId && !ids.includes(selectedId)) ids.unshift(selectedId);

  let history = [];
  if (selectedId) {
    for (let i = 1; i < data.length; i++) {
      if (data[i][0] === selectedId) {
        history.push({
          date: Utilities.formatDate(new Date(data[i][1]), "Asia/Tokyo", "yy/MM/dd"),
          weight: data[i][2],
          kinshi: data[i][3],
          size: data[i][4],
          memo: data[i][5]
        });
      }
    }
  }

  const t = HtmlService.createTemplateFromFile("index");
  t.ids = ids;
  t.selectedId = selectedId;
  t.history = history;
  return t.evaluate();
}

function addData(id, weight, kinshi, size, memo) {
  SpreadsheetApp.openById(YOUER_ID)
    .getSheetByName("data")
    .appendRow([id, new Date(), weight, kinshi, size, memo]);
}

function getHistoryById(id) {
  const v = SpreadsheetApp.openById(YOUER_ID)
    .getSheetByName("data").getDataRange().getValues();

  let h = [];
  for (let i = 1; i < v.length; i++) {
    if (v[i][0] === id) {
      h.push({
        date: Utilities.formatDate(new Date(v[i][1]), "Asia/Tokyo", "yy/MM/dd"),
        weight: v[i][2],
        kinshi: v[i][3],
        size: v[i][4],
        memo: v[i][5]
      });
    }
  }
  return h;
}

function getInfo(id){
  const ss = SpreadsheetApp.openById(YOUER_ID);
  const sh = ss.getSheetByName("info");
  if(!sh) return {lineage:"", parent:""};

  const v = sh.getDataRange().getValues();
  for(let i=1;i<v.length;i++){
    if(v[i][0]===id){
      return {lineage:v[i][1]||"", parent:v[i][2]||""};
    }
  }
  return {lineage:"", parent:""};
}

function saveInfo(id,type,value){
  const ss = SpreadsheetApp.openById(YOUER_ID);
  const sh = ss.getSheetByName("info") || ss.insertSheet("info");
  const v = sh.getDataRange().getValues();

  for(let i=1;i<v.length;i++){
    if(v[i][0]===id){
      sh.getRange(i+1, type==="lineage"?2:3).setValue(value);
      return;
    }
  }
  sh.appendRow([id, type==="lineage"?value:"", type==="parent"?value:""]);
}
