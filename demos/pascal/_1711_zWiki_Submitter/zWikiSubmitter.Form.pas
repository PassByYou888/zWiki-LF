unit zWikiSubmitter.Form;
{ ============================================================================
  zWikiSubmitter.Form - external tool-flow submission console for zWiki-LF.

  Simulates what a crawler (zCrawl-LF / zColly-LF ...) or a remote script does:
  fill title / body / source / url and push it into the wiki review queue via
  LingoFuse wiki.submit (single) or wiki.ingest (batch).  The review itself
  happens on the web UI or in _1712_zWiki_Review.

  --auto mode:
    _1711_zWiki_Submitter.exe --auto --title=... --base=<repo>
                              --json=<result.json> --log=<run.log> --shot=<screen.png>
  ============================================================================ }
{$mode delphi}{$H+}
{$CODEPAGE UTF8}

interface

uses
  SysUtils, Classes, Controls, Forms, StdCtrls, ExtCtrls, Graphics, Dialogs, Windows,
  Z.Core, Z.PascalStrings, Z.UPascalStrings,
  Wiki.Types, Wiki.Facade, WikiDemo.Kit;

type
  TfrmWikiSubmitter = class(TForm)
    pnlHeader: TPanel;
    lblTitle: TLabel;
    lblSub: TLabel;
    pnlBody: TPanel;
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
    procedure tmrAutoTimer(Sender: TObject);
  private
    FFacade: TWIKIFacade;
    FAuto: Boolean;
    FLog: TStringList;
    FBase: string;
    FJsonPath, FLogPath, FShotPath: string;
    FLastOk: Boolean;
    FLastSummary: string;
    FLastSid: Integer;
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

function DefaultBody: string;
begin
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
      SetStatus('失败：标题不能为空');
      Exit;
    end;
  r := FFacade.Submit(Trim(edtTitle.Text), memBody.Text, Trim(edtSource.Text),
    Trim(edtAuthor.Text), Trim(edtSummary.Text), CategoryCode, Trim(edtTags.Text),
    Trim(edtUrl.Text), Trim(edtDedupe.Text));
  FLastOk := r.Ok;
  if not r.Ok then
    begin
      AppendLog('提交失败：' + r.ErrorCode + ': ' + r.ErrorMessage);
      SetStatus('提交失败：' + r.ErrorMessage);
      Exit;
    end;
  FLastSid := r.Id;
  FLastSummary := r.Summary.Text;
  AppendLog('提交：' + r.Summary);
  SetStatus('已提交：提交编号 #' + IntToStr(r.Id) + '，状态 ' + r.Status.Text);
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
    base := '爬虫批量回传条目';
  items := '[{"title":' + JsonQuote(base + '（要点 1）') +
    ',"content":' + JsonQuote('## 要点 1' + #10#10 + memBody.Text) +
    ',"url":' + JsonQuote(Trim(edtUrl.Text) + '#p1') + '}' +
    ',{"title":' + JsonQuote(base + '（要点 2）') +
    ',"content":' + JsonQuote('## 要点 2' + #10#10 + memBody.Text) +
    ',"url":' + JsonQuote(Trim(edtUrl.Text) + '#p2') + '}]';
  r := FFacade.Ingest(TPascalString(items), Trim(edtSource.Text), Trim(edtAuthor.Text),
    CategoryCode, Trim(edtTags.Text));
  FLastOk := r.Ok;
  if not r.Ok then
    begin
      AppendLog('批量提交失败：' + r.ErrorCode + ': ' + r.ErrorMessage);
      SetStatus('批量提交失败：' + r.ErrorMessage);
      Exit;
    end;
  FLastSummary := r.Summary.Text;
  AppendLog('批量提交：' + r.Summary);
  SetStatus('批量提交完成：' + FLastSummary);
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
      AppendLog('查询队列失败：' + r.ErrorCode + ': ' + r.ErrorMessage);
      Exit;
    end;
  AppendLog('审核队列：' + r.Summary);
  SetStatus('审核队列：' + r.Summary);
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
  FBase := CmdValue('base', '');
  FJsonPath := CmdValue('json', CapSideFile('result.json'));
  FLogPath := CmdValue('log', CapSideFile('run.log'));
  FShotPath := CmdValue('shot', CapSideFile('screen.png'));
  if FBase = '' then
    FBase := ExtractFileDir(ExtractFileDir(ParamStr(0)));
  if memBody.Lines.Count = 0 then
    memBody.Text := DefaultBody;
  if CmdValue('title', '') <> '' then
    edtTitle.Text := CmdValue('title', '');
  if CmdValue('dedupe', '') <> '' then
    edtDedupe.Text := CmdValue('dedupe', '');
  FFacade := TWIKIFacade.Create(FBase, WIKI_DEFAULT_ENDPOINT, True);
  AppendLog('zWiki-LF Submitter 已启动；服务端点 ipc:wiki');
  if FAuto then
    begin
      tmrAuto.Enabled := True;
      SetStatus('自动模式：连接 zWiki-LF…');
    end
  else
    SetStatus('就绪：填写条目后提交');
end;

procedure TfrmWikiSubmitter.FormDestroy(Sender: TObject);
begin
  if FFacade <> nil then
    FFacade.Free;
  if FLog <> nil then
    FLog.Free;
end;

function TfrmWikiSubmitter.RunAuto: Boolean;
begin
  Result := False;
  SetStatus('连接 zWiki-LF 服务…');
  if not FFacade.EnsureService then
    begin
      AppendLog('服务不可用：' + FFacade.LastMessage.Text);
      SetStatus('失败：服务不可用');
      Exit;
    end;
  AppendLog('服务：' + FFacade.Info.Summary);
  if Trim(edtTitle.Text) = '爬虫回传：LingoFuse 外部提交流实践' then
    edtTitle.Text := Trim(edtTitle.Text) + '-' + FormatDateTime('hhnnss', Now);
  if Trim(edtDedupe.Text) <> '' then
    edtDedupe.Text := Trim(edtDedupe.Text) + '-' + FormatDateTime('hhnnss', Now);
  Application.ProcessMessages;
  if not DoSubmit then
    Exit;
  DoQueue;
  SetStatus('完成：已提交 #' + IntToStr(FLastSid) + ' 到审核队列');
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
      AppendLog('截图：' + FShotPath + ' [' + detail + ']')
    else
      AppendLog('截图失败：' + detail);
  except
    on e: Exception do
      AppendLog('截图异常：' + e.Message);
  end;
  json := '{"ok":' + BoolToStr(ok, True) +
    ',"submission_id":' + IntToStr(FLastSid) +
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