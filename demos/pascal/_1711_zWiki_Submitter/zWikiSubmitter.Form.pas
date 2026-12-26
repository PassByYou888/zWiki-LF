unit zWikiSubmitter.Form;
{ ============================================================================
  zWikiSubmitter.Form - modern bilingual external tool-flow submission UI.

  Crawlers / remote scripts submit into the review queue through LingoFuse
  wiki.submit (single) or wiki.ingest (batch). Layout in zWikiSubmitter.Form.lfm.

  --auto mode:
    _1711_zWiki_Submitter.exe --auto --title=... --base=<repo>
                              --json=<result.json> --log=<run.log> --shot=<screen.png>
  --lang=en|zh-CN selects the UI language (persisted in desktop_ui.ini).
  ============================================================================ }
{$mode delphi}{$H+}
{$CODEPAGE UTF8}

interface

uses
  SysUtils, Classes, Controls, Forms, StdCtrls, Buttons, ExtCtrls, Graphics, Dialogs, Windows,
  Z.Core, Z.PascalStrings, Z.UPascalStrings,
  Wiki.Types, Wiki.Facade, WikiDemo.Kit, Wiki.UiKit;

type
  TfrmWikiSubmitter = class(TForm)
    pnlHeader: TPanel;
    pnlAccent: TPanel;
    pnlBrand: TPanel;
    lblBrand: TLabel;
    lblTitle: TLabel;
    lblSub: TLabel;
    btnLangZh: TButton;
    btnLangEn: TButton;
    pnlHeaderLine: TPanel;
    pnlBody: TPanel;
    pnlCard: TPanel;
    lblSource: TLabel;
    edtSource: TEdit;
    lblAuthor: TLabel;
    edtAuthor: TEdit;
    lblCategory: TLabel;
    cboCategory: TComboBox;
    lblSummary: TLabel;
    edtSummary: TEdit;
    lblTitle2: TLabel;
    edtTitle: TEdit;
    lblUrl: TLabel;
    edtUrl: TEdit;
    lblTags: TLabel;
    edtTags: TEdit;
    lblDedupe: TLabel;
    edtDedupe: TEdit;
    lblBody: TLabel;
    memBody: TMemo;
    btnSubmit: TButton;
    btnIngest: TButton;
    btnQueue: TButton;
    lblStatus: TLabel;
    memLog: TMemo;
    tmrAuto: TTimer;
    procedure FormCreate(Sender: TObject);
    procedure FormDestroy(Sender: TObject);
    procedure btnSubmitClick(Sender: TObject);
    procedure btnIngestClick(Sender: TObject);
    procedure btnQueueClick(Sender: TObject);
    procedure btnLangZhClick(Sender: TObject);
    procedure btnLangEnClick(Sender: TObject);
    procedure tmrAutoTimer(Sender: TObject);
  private
    FFacade: TWIKIFacade;
    FAuto: Boolean;
    FLang: string;
    FLog: TStringList;
    FBase: string;
    FJsonPath, FLogPath, FShotPath: string;
    FLastOk: Boolean;
    FLastSummary: string;
    FLastSid: Integer;
    function L(const Zh, En: string): string;
    procedure ApplyLanguage;
    procedure SwitchLanguage(const NewLang: string);
    procedure AppendLog(const S: string);
    procedure SetStatus(const S: string);
    function CategoryCode: string;
    function DoSubmit: Boolean;
    function DoIngest: Boolean;
    function DoQueue: Boolean;
    function RunAuto: Boolean;
    procedure SaveEvidence(ok: Boolean);
  end;

var
  frmWikiSubmitter: TfrmWikiSubmitter;

implementation

{$R *.lfm}

const
  CATEGORY_CODES: array[0..7] of string =
    ('general', 'docs', 'python', 'lingofuse', 'pascal', 'ai', 'devops', 'research');
  CATEGORY_ZH: array[0..7] of string =
    ('general（综合）', 'docs（文档）', 'python（Python）', 'lingofuse（LingoFuse）',
     'pascal（Pascal）', 'ai（AI）', 'devops（DevOps）', 'research（研究）');
  CATEGORY_EN: array[0..7] of string =
    ('general (General)', 'docs (Documentation)', 'python (Python)', 'lingofuse (LingoFuse)',
     'pascal (Pascal)', 'ai (AI)', 'devops (DevOps)', 'research (Research)');

const
  DEFAULT_SUMMARY_ZH = '爬虫抓取条目，回传待审核';
  DEFAULT_SUMMARY_EN = 'Crawled item submitted for review';
  DEFAULT_TITLE_ZH = '爬虫回传：LingoFuse 外部提交流实践';
  DEFAULT_TITLE_EN = 'Crawler submission: LingoFuse external submission workflow';
  DEFAULT_TAGS_ZH = '爬虫, LingoFuse, 外部提交';
  DEFAULT_TAGS_EN = 'crawler, LingoFuse, external submission';

function DefaultBody(const Lang: string): string;
begin
  if Lang = 'en' then
    Result :=
      '# Crawled result' + #13#10 + #13#10 +
      '- Page title: LingoFuse as a service · external submission flow' + #13#10 +
      '- Crawler: zCrawl-LF (Scrapy 2.20 backend)' + #13#10 +
      '- Pipeline: wiki.submit (LingoFuse App "Wiki", endpoint ipc:wiki)' + #13#10 + #13#10 +
      '## Excerpt' + #13#10 + #13#10 +
      'The crawler submits the extracted item to the zWiki-LF review queue. ' +
      'Once a reviewer approves it, a page is created automatically and keeps ' +
      'its source, author, original URL and submission id.' + #13#10 + #13#10 +
      '> Submitted by an external tool flow; awaiting human review.' + #13#10
  else
    Result :=
      '# 抓取结果' + #13#10 + #13#10 +
      '- 页面标题：LingoFuse 服务化实践 · 外部提交流' + #13#10 +
      '- 抓取工具：zCrawl-LF（Scrapy 2.20 后端）' + #13#10 +
      '- 回传方式：wiki.submit（LingoFuse App "Wiki"，端点 ipc:wiki）' + #13#10 + #13#10 +
      '## 正文摘录' + #13#10 + #13#10 +
      '爬虫把抽取到的条目提交到 zWiki-LF 的审核队列，审核人批准后自动建页，' +
      '并保留来源、作者、原链接与提交编号。' + #13#10 + #13#10 +
      '> 该条目由外部工具流提交，等待人工审核。' + #13#10;
end;

function TfrmWikiSubmitter.L(const Zh, En: string): string;
begin
  Result := UiLoc(FLang, Zh, En);
end;

procedure TfrmWikiSubmitter.ApplyLanguage;
var
  i, keepIdx: Integer;
begin
  keepIdx := cboCategory.ItemIndex;
  cboCategory.Items.BeginUpdate;
  try
    cboCategory.Items.Clear;
    for i := 0 to High(CATEGORY_CODES) do
      if FLang = 'en' then
        cboCategory.Items.Add(CATEGORY_EN[i])
      else
        cboCategory.Items.Add(CATEGORY_ZH[i]);
    if (keepIdx < 0) or (keepIdx > High(CATEGORY_CODES)) then
      keepIdx := 2;
    cboCategory.ItemIndex := keepIdx;
  finally
    cboCategory.Items.EndUpdate;
  end;

  if FLang = 'en' then
    begin
      Caption := 'zWiki Submitter';
      lblSub.Caption := 'External tool-flow intake · crawlers / remote scripts → wiki.submit / wiki.ingest → review queue';
      lblSource.Caption := 'Source tool';
      lblAuthor.Caption := 'Submitter';
      lblCategory.Caption := 'Category';
      lblSummary.Caption := 'Summary';
      lblTitle2.Caption := 'Item title';
      lblUrl.Caption := 'Original URL';
      lblTags.Caption := 'Tags';
      lblDedupe.Caption := 'Dedupe key';
      lblBody.Caption := 'Body (Markdown)';
      btnSubmit.Caption := 'Submit to review queue (wiki.submit)';
      btnIngest.Caption := 'Batch submit two items (wiki.ingest)';
      btnQueue.Caption := 'View pending queue';
      lblStatus.Caption := 'Ready · fill the item and submit';
      if (Trim(edtSummary.Text) = '') or (edtSummary.Text = DEFAULT_SUMMARY_ZH) or
         (edtSummary.Text = DEFAULT_SUMMARY_EN) then
        edtSummary.Text := DEFAULT_SUMMARY_EN;
      if (Trim(edtTitle.Text) = '') or (edtTitle.Text = DEFAULT_TITLE_ZH) or
         (edtTitle.Text = DEFAULT_TITLE_EN) then
        edtTitle.Text := DEFAULT_TITLE_EN;
      if (Trim(edtTags.Text) = '') or (edtTags.Text = DEFAULT_TAGS_ZH) or
         (edtTags.Text = DEFAULT_TAGS_EN) then
        edtTags.Text := DEFAULT_TAGS_EN;
    end
  else
    begin
      Caption := 'zWiki Submitter';
      lblSub.Caption := '外部工具流提交台 · 爬虫 / 远程脚本 → wiki.submit / wiki.ingest → 审核队列（LingoFuse ipc:wiki）';
      lblSource.Caption := '来源工具';
      lblAuthor.Caption := '提交者';
      lblCategory.Caption := '分类';
      lblSummary.Caption := '摘要';
      lblTitle2.Caption := '条目标题';
      lblUrl.Caption := '原始链接';
      lblTags.Caption := '标签';
      lblDedupe.Caption := '去重键';
      lblBody.Caption := '正文（Markdown）';
      btnSubmit.Caption := '提交到审核队列（wiki.submit）';
      btnIngest.Caption := '批量提交两条（wiki.ingest）';
      btnQueue.Caption := '查看待审核队列';
      lblStatus.Caption := '就绪：填写条目后提交';
      if (Trim(edtSummary.Text) = '') or (edtSummary.Text = DEFAULT_SUMMARY_ZH) or
         (edtSummary.Text = DEFAULT_SUMMARY_EN) then
        edtSummary.Text := DEFAULT_SUMMARY_ZH;
      if (Trim(edtTitle.Text) = '') or (edtTitle.Text = DEFAULT_TITLE_ZH) or
         (edtTitle.Text = DEFAULT_TITLE_EN) then
        edtTitle.Text := DEFAULT_TITLE_ZH;
      if (Trim(edtTags.Text) = '') or (edtTags.Text = DEFAULT_TAGS_ZH) or
         (edtTags.Text = DEFAULT_TAGS_EN) then
        edtTags.Text := DEFAULT_TAGS_ZH;
    end;

  if (Trim(memBody.Text) = '') or (memBody.Text = DefaultBody('en')) or
     (memBody.Text = DefaultBody('zh-CN')) then
    memBody.Text := DefaultBody(FLang);

  UiStylePrimary(btnSubmit);
  UiStyleSecondary(btnIngest);
  UiStyleSecondary(btnQueue);
  UiStyleLang(btnLangZh, FLang <> 'en');
  UiStyleLang(btnLangEn, FLang = 'en');
  pnlAccent.Color := UI_COLOR_ACCENT;
  pnlBrand.Color := UI_COLOR_ACCENT;
  pnlHeader.Color := UI_COLOR_CARD;
  pnlHeaderLine.Color := UI_COLOR_BORDER;
  pnlBody.Color := UI_COLOR_BG;
  pnlCard.Color := UI_COLOR_CARD;
  lblTitle.Font.Color := 2758415;
  lblSub.Font.Color := 9139300;
  lblStatus.Font.Color := UI_COLOR_ACCENT;
  memLog.Color := UI_COLOR_BG;
end;

procedure TfrmWikiSubmitter.SwitchLanguage(const NewLang: string);
var
  saved: Boolean;
begin
  if NewLang = FLang then
    Exit;
  FLang := NewLang;
  UiSaveLang('submitter', FLang, saved);
  ApplyLanguage;
  if not FAuto then
    lblStatus.Caption := L('就绪：填写条目后提交', 'Ready · fill the item and submit');
end;

procedure TfrmWikiSubmitter.btnLangZhClick(Sender: TObject);
begin
  SwitchLanguage('zh-CN');
end;

procedure TfrmWikiSubmitter.btnLangEnClick(Sender: TObject);
begin
  SwitchLanguage('en');
end;

procedure TfrmWikiSubmitter.AppendLog(const S: string);
begin
  if memLog <> nil then
    memLog.Lines.Add(S);
  if FLog <> nil then
    begin
      FLog.Add(FormatDateTime('yyyy-mm-dd hh:nn:ss', Now) + ' ' + S);
      if FLogPath <> '' then
        try
          FLog.SaveToFile(FLogPath);
        except
        end;
    end;
end;

procedure TfrmWikiSubmitter.SetStatus(const S: string);
begin
  if lblStatus <> nil then
    lblStatus.Caption := S;
  lblStatus.Update;
  Application.ProcessMessages;
end;

function TfrmWikiSubmitter.CategoryCode: string;
begin
  if (cboCategory.ItemIndex >= Low(CATEGORY_CODES)) and (cboCategory.ItemIndex <= High(CATEGORY_CODES)) then
    Result := CATEGORY_CODES[cboCategory.ItemIndex]
  else
    Result := 'general';
end;

function TfrmWikiSubmitter.DoSubmit: Boolean;
var
  r: TWIKISubmission;
begin
  Result := False;
  if Trim(edtTitle.Text) = '' then
    begin
      SetStatus(L('失败：标题不能为空', 'Failed: title is required'));
      Exit;
    end;
  r := FFacade.Submit(Trim(edtTitle.Text), memBody.Text, Trim(edtSource.Text),
    Trim(edtAuthor.Text), Trim(edtSummary.Text), CategoryCode, Trim(edtTags.Text),
    Trim(edtUrl.Text), Trim(edtDedupe.Text));
  FLastOk := r.Ok;
  if not r.Ok then
    begin
      AppendLog(L('提交失败：', 'Submit failed: ') + r.ErrorCode + ': ' + r.ErrorMessage);
      SetStatus(L('提交失败：', 'Submit failed: ') + r.ErrorMessage);
      Exit;
    end;
  FLastSid := r.Id;
  FLastSummary := r.Summary.Text;
  AppendLog(L('已提交：', 'Submitted: ') + '#' + IntToStr(r.Id) + ' · ' + r.Status.Text);
  SetStatus(L('已提交：提交编号 #', 'Submitted: id #') + IntToStr(r.Id) +
    L('，状态 ', ', status ') + r.Status.Text);
  Result := True;
end;

function TfrmWikiSubmitter.DoIngest: Boolean;
var
  base, items: string;
  r: TWIKIIngestResult;
begin
  Result := False;
  base := Trim(edtTitle.Text);
  if base = '' then
    base := L('爬虫批量回传条目', 'Crawler batch item');
  items := '[{"title":' + JsonQuote(base + L('（要点 1）', ' (point 1)')) +
    ',"content":' + JsonQuote('## ' + L('要点 1', 'Point 1') + #10#10 + memBody.Text) +
    ',"url":' + JsonQuote(Trim(edtUrl.Text) + '#p1') + '}' +
    ',{"title":' + JsonQuote(base + L('（要点 2）', ' (point 2)')) +
    ',"content":' + JsonQuote('## ' + L('要点 2', 'Point 2') + #10#10 + memBody.Text) +
    ',"url":' + JsonQuote(Trim(edtUrl.Text) + '#p2') + '}]';
  r := FFacade.Ingest(TPascalString(items), Trim(edtSource.Text), Trim(edtAuthor.Text),
    CategoryCode, Trim(edtTags.Text));
  FLastOk := r.Ok;
  if not r.Ok then
    begin
      AppendLog(L('批量提交失败：', 'Batch submit failed: ') + r.ErrorCode + ': ' + r.ErrorMessage);
      SetStatus(L('批量提交失败：', 'Batch submit failed: ') + r.ErrorMessage);
      Exit;
    end;
  FLastSummary := r.Summary.Text;
  AppendLog(L('批量提交完成', 'Batch submitted'));
  SetStatus(L('批量提交完成', 'Batch submit completed'));
  Result := True;
end;

function TfrmWikiSubmitter.DoQueue: Boolean;
var
  r: TWIKISubmissionList;
begin
  Result := False;
  r := FFacade.Submissions('pending', 50);
  if not r.Ok then
    begin
      AppendLog(L('查询队列失败：', 'Queue query failed: ') + r.ErrorCode + ': ' + r.ErrorMessage);
      Exit;
    end;
  if FLang = 'en' then
    AppendLog('Pending queue: ' + IntToStr(r.Pending) + ' pending · ' +
      IntToStr(r.Approved) + ' approved · ' + IntToStr(r.Rejected) + ' rejected')
  else
    AppendLog('待审核队列：待审核 ' + IntToStr(r.Pending) + ' · 已批准 ' +
      IntToStr(r.Approved) + ' · 已驳回 ' + IntToStr(r.Rejected));
  SetStatus(L('待审核队列：待审核 ', 'Pending queue: ') + IntToStr(r.Pending) +
    L(' · 已批准 ', ' pending · ') + IntToStr(r.Approved) +
    L(' · 已驳回 ', ' approved · ') + IntToStr(r.Rejected) + L(' 已驳回', ' rejected'));
  Result := True;
end;

procedure TfrmWikiSubmitter.btnSubmitClick(Sender: TObject);
begin
  if DoSubmit then
    DoQueue;
end;

procedure TfrmWikiSubmitter.btnIngestClick(Sender: TObject);
begin
  if DoIngest then
    DoQueue;
end;

procedure TfrmWikiSubmitter.btnQueueClick(Sender: TObject);
begin
  DoQueue;
end;

procedure TfrmWikiSubmitter.FormCreate(Sender: TObject);
begin
  FAuto := HasCmd('auto');
  FLastOk := False;
  FLastSummary := '';
  FLastSid := 0;
  FLog := TStringList.Create;
  UiLoadLang('submitter', FLang);
  FBase := CmdValue('base', '');
  FJsonPath := CmdValue('json', CapSideFile('result.json'));
  FLogPath := CmdValue('log', CapSideFile('run.log'));
  FShotPath := CmdValue('shot', CapSideFile('screen.png'));
  ApplyLanguage;
  if CmdValue('title', '') <> '' then
    edtTitle.Text := CmdValue('title', '');
  if CmdValue('dedupe', '') <> '' then
    edtDedupe.Text := CmdValue('dedupe', '');
  if FBase = '' then
    FBase := ExtractFileDir(ExtractFileDir(ParamStr(0)));
  FFacade := TWIKIFacade.Create(FBase, WIKI_DEFAULT_ENDPOINT, True);
  AppendLog(L('zWiki Submitter 已启动；服务端点 ipc:wiki',
    'zWiki Submitter started; service endpoint ipc:wiki'));
  if FAuto then
    begin
      tmrAuto.Enabled := True;
      SetStatus(L('自动模式：连接 zWiki-LF…', 'Auto mode: connecting to zWiki-LF…'));
    end
  else
    SetStatus(L('就绪：填写条目后提交', 'Ready · fill the item and submit'));
end;

procedure TfrmWikiSubmitter.FormDestroy(Sender: TObject);
begin
  if FFacade <> nil then
    FFacade.Free;
  if FLog <> nil then
    FLog.Free;
end;

function TfrmWikiSubmitter.RunAuto: Boolean;
var
  t: string;
begin
  Result := False;
  SetStatus(L('连接 zWiki-LF 服务…', 'Connecting to zWiki-LF…'));
  if not FFacade.EnsureService then
    begin
      AppendLog(L('服务不可用：', 'Service unavailable: ') + FFacade.LastMessage.Text);
      SetStatus(L('失败：服务不可用', 'Failed: service unavailable'));
      Exit;
    end;
  AppendLog(L('服务已连接：', 'Service connected: ') + WIKI_DEFAULT_ENDPOINT);
  t := Trim(edtTitle.Text);
  if (t = DEFAULT_TITLE_ZH) or (t = DEFAULT_TITLE_EN) then
    edtTitle.Text := t + '-' + FormatDateTime('hhnnss', Now);
  if Trim(edtDedupe.Text) <> '' then
    edtDedupe.Text := Trim(edtDedupe.Text) + '-' + FormatDateTime('hhnnss', Now);
  Application.ProcessMessages;
  if not DoSubmit then
    Exit;
  DoQueue;
  SetStatus(L('完成：已提交 #', 'Done: submitted #') + IntToStr(FLastSid) +
    L(' 到审核队列', ' to the review queue'));
  AppendLog('DEMO_OK');
  Result := True;
end;

procedure TfrmWikiSubmitter.tmrAutoTimer(Sender: TObject);
var
  ok: Boolean;
begin
  tmrAuto.Enabled := False;
  ok := RunAuto;
  Application.ProcessMessages;
  Sleep(400);
  Application.ProcessMessages;
  SaveEvidence(ok);
  Close;
end;

procedure TfrmWikiSubmitter.SaveEvidence(ok: Boolean);
var
  detail, json: string;
begin
  try
    if CapCaptureForm(Self, FShotPath, detail) then
      AppendLog(L('截图：', 'Screenshot: ') + FShotPath + ' [' + detail + ']')
    else
      AppendLog(L('截图失败：', 'Screenshot failed: ') + detail);
  except
    on e: Exception do
      AppendLog(L('截图异常：', 'Screenshot error: ') + e.Message);
  end;
  json := '{"ok":' + BoolToStr(ok, True) +
    ',"submission_id":' + IntToStr(FLastSid) +
    ',"lang":"' + FLang + '"' +
    ',"title":"' + StringReplace(Trim(edtTitle.Text), '"', '\"', [rfReplaceAll]) + '"' +
    ',"summary":"' + StringReplace(FLastSummary, '"', '\"', [rfReplaceAll]) + '"' +
    ',"screenshot":"' + StringReplace(FShotPath, '\', '\\', [rfReplaceAll]) + '"' +
    ',"ts":"' + FormatDateTime('yyyy-mm-dd hh:nn:ss', Now) + '"}';
  CapWriteText(FJsonPath, json);
  try
    FLog.SaveToFile(FLogPath);
  except
  end;
end;

end.