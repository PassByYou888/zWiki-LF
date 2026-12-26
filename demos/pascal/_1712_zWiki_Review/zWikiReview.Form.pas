unit zWikiReview.Form;
{ ============================================================================
  zWikiReview.Form - modern bilingual review workbench for external submissions.

  Left: pending queue (wiki.submissions). Right: submission detail with
  reviewer / note and approve / reject actions (wiki.review).

  --auto mode:
    _1712_zWiki_Review.exe --auto [--id=N] [--action=approve|reject|none]
                           --base=<repo> --json=<result.json> --log=<run.log> --shot=<screen.png>
  --lang=en|zh-CN selects the UI language (persisted in desktop_ui.ini).
  ============================================================================ }
{$mode delphi}{$H+}
{$CODEPAGE UTF8}

interface

uses
  SysUtils, Classes, Controls, Forms, StdCtrls, Buttons, ExtCtrls, Graphics, Dialogs, Windows,
  Z.Core, Z.PascalStrings, Z.UPascalStrings, Z.Json,
  Wiki.Types, Wiki.Json, Wiki.Facade, WikiDemo.Kit, Wiki.UiKit;

type
  TfrmWikiReview = class(TForm)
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
    pnlTopbar: TPanel;
    btnRefresh: TButton;
    lblCounts: TLabel;
    pnlList: TPanel;
    lblQueue: TLabel;
    lstQueue: TListBox;
    pnlDetail: TPanel;
    lblTitle2: TLabel;
    lblMeta: TLabel;
    pnlDetailLine: TPanel;
    lblPreview: TLabel;
    memPreview: TMemo;
    lblReviewer: TLabel;
    edtReviewer: TEdit;
    lblNote: TLabel;
    edtNote: TEdit;
    btnApprove: TButton;
    btnReject: TButton;
    lblStatus: TLabel;
    memLog: TMemo;
    tmrAuto: TTimer;
    procedure FormCreate(Sender: TObject);
    procedure FormDestroy(Sender: TObject);
    procedure btnRefreshClick(Sender: TObject);
    procedure lstQueueClick(Sender: TObject);
    procedure btnApproveClick(Sender: TObject);
    procedure btnRejectClick(Sender: TObject);
    procedure btnLangZhClick(Sender: TObject);
    procedure btnLangEnClick(Sender: TObject);
    procedure tmrAutoTimer(Sender: TObject);
  private
    FFacade: TWIKIFacade;
    FAuto: Boolean;
    FLang: string;
    FIds: TStringList;
    FLog: TStringList;
    FBase: string;
    FJsonPath, FLogPath, FShotPath: string;
    FCurrentId: Integer;
    FLastOk: Boolean;
    FLastSummary: string;
    FLastAction: string;
    function L(const Zh, En: string): string;
    procedure ApplyLanguage;
    procedure SwitchLanguage(const NewLang: string);
    procedure AppendLog(const S: string);
    procedure SetStatus(const S: string);
    function RefreshQueue: Boolean;
    function ShowDetail(Id: Integer): Boolean;
    function DoReview(const Action: string): Boolean;
    function RunAuto: Boolean;
    procedure SaveEvidence(ok: Boolean);
  end;

var
  frmWikiReview: TfrmWikiReview;

implementation

{$R *.lfm}

const
  DEFAULT_NOTE_ZH = '人工复核通过，批准入库';
  DEFAULT_NOTE_EN = 'Approved after manual review';

function TfrmWikiReview.L(const Zh, En: string): string;
begin
  Result := UiLoc(FLang, Zh, En);
end;

procedure TfrmWikiReview.ApplyLanguage;
begin
  if FLang = 'en' then
    begin
      Caption := 'zWiki Review';
      lblSub.Caption := 'Review workbench · inspect crawler / remote submissions · approve or reject';
      lblQueue.Caption := 'Pending queue';
      lblPreview.Caption := 'Submission body (Markdown)';
      lblReviewer.Caption := 'Reviewer';
      lblNote.Caption := 'Review note';
      btnRefresh.Caption := 'Refresh pending queue';
      btnApprove.Caption := 'Approve (wiki.review)';
      btnReject.Caption := 'Reject (wiki.review)';
      lblCounts.Caption := 'Pending — · Approved — · Rejected —';
      lblTitle2.Caption := '(No submission selected)';
      lblMeta.Caption := 'Submission — · Source — · Author —';
      lblStatus.Caption := 'Ready · refresh the queue and choose a submission';
      if (Trim(edtNote.Text) = '') or (edtNote.Text = DEFAULT_NOTE_ZH) or
         (edtNote.Text = DEFAULT_NOTE_EN) then
        edtNote.Text := DEFAULT_NOTE_EN;
      edtReviewer.Text := 'pascal-reviewer';
    end
  else
    begin
      Caption := 'zWiki Review';
      lblSub.Caption := '外部提交审核工作台 · 查看爬虫 / 远程提交 · 批准入库或驳回（LingoFuse ipc:wiki）';
      lblQueue.Caption := '待审核队列';
      lblPreview.Caption := '提交正文（Markdown）';
      lblReviewer.Caption := '审核人';
      lblNote.Caption := '审核备注';
      btnRefresh.Caption := '刷新待审核队列';
      btnApprove.Caption := '批准入库（approve）';
      btnReject.Caption := '驳回（reject）';
      lblCounts.Caption := '待审核 — · 已批准 — · 已驳回 —';
      lblTitle2.Caption := '（未选择提交）';
      lblMeta.Caption := '提交编号 — · 来源 — · 作者 —';
      lblStatus.Caption := '就绪：刷新队列后选择一条提交';
      if (Trim(edtNote.Text) = '') or (edtNote.Text = DEFAULT_NOTE_ZH) or
         (edtNote.Text = DEFAULT_NOTE_EN) then
        edtNote.Text := DEFAULT_NOTE_ZH;
      edtReviewer.Text := 'pascal-reviewer';
    end;
  UiStylePrimary(btnRefresh);
  UiStylePrimary(btnApprove);
  UiStyleDanger(btnReject);
  UiStyleLang(btnLangZh, FLang <> 'en');
  UiStyleLang(btnLangEn, FLang = 'en');
  pnlAccent.Color := UI_COLOR_ACCENT;
  pnlBrand.Color := UI_COLOR_ACCENT;
  pnlHeader.Color := UI_COLOR_CARD;
  pnlHeaderLine.Color := UI_COLOR_BORDER;
  pnlDetailLine.Color := UI_COLOR_BORDER;
  pnlBody.Color := UI_COLOR_BG;
  pnlTopbar.Color := UI_COLOR_CARD;
  pnlList.Color := UI_COLOR_CARD;
  pnlDetail.Color := UI_COLOR_CARD;
  lblTitle.Font.Color := 2758415;
  lblSub.Font.Color := 9139300;
  lblTitle2.Font.Color := 2758415;
  lblMeta.Font.Color := 9139300;
  lblQueue.Font.Color := 2758415;
  lblPreview.Font.Color := 2758415;
  lblStatus.Font.Color := UI_COLOR_ACCENT;
  memLog.Color := UI_COLOR_BG;
end;

procedure TfrmWikiReview.SwitchLanguage(const NewLang: string);
var
  saved: Boolean;
begin
  if NewLang = FLang then
    Exit;
  FLang := NewLang;
  UiSaveLang('review', FLang, saved);
  ApplyLanguage;
  if not FAuto then
    lblStatus.Caption := L('就绪：刷新队列后选择一条提交',
      'Ready · refresh the queue and choose a submission');
  if (FCurrentId > 0) and (FFacade <> nil) then
    ShowDetail(FCurrentId);
end;

procedure TfrmWikiReview.btnLangZhClick(Sender: TObject);
begin
  SwitchLanguage('zh-CN');
end;

procedure TfrmWikiReview.btnLangEnClick(Sender: TObject);
begin
  SwitchLanguage('en');
end;

procedure TfrmWikiReview.AppendLog(const S: string);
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

procedure TfrmWikiReview.SetStatus(const S: string);
begin
  if lblStatus <> nil then
    lblStatus.Caption := S;
  lblStatus.Update;
  Application.ProcessMessages;
end;

function TfrmWikiReview.RefreshQueue: Boolean;
var
  r: TWIKISubmissionList;
  wrap: TZ_JsonObject;
  arr: TZ_JsonArray;
  i: Integer;
  item: TZ_JsonObject;
begin
  Result := False;
  r := FFacade.Submissions('pending', 100);
  if not r.Ok then
    begin
      AppendLog(L('刷新队列失败：', 'Refresh failed: ') + r.ErrorCode + ': ' + r.ErrorMessage);
      SetStatus(L('刷新队列失败：', 'Refresh failed: ') + r.ErrorMessage);
      Exit;
    end;
  if FLang = 'en' then
    lblCounts.Caption := 'Pending ' + IntToStr(r.Pending) + ' · Approved ' +
      IntToStr(r.Approved) + ' · Rejected ' + IntToStr(r.Rejected)
  else
    lblCounts.Caption := '待审核 ' + IntToStr(r.Pending) + ' · 已批准 ' +
      IntToStr(r.Approved) + ' · 已驳回 ' + IntToStr(r.Rejected);
  lstQueue.Items.BeginUpdate;
  try
    lstQueue.Items.Clear;
    FIds.Clear;
    wrap := TZ_JsonObject.Create;
    try
      if Trim(r.SubmissionsJson.Text) <> '' then
        wrap.ParseText('{"a":' + r.SubmissionsJson.Text + '}', True);
      arr := WIKIArr(wrap, 'a');
      if arr <> nil then
        for i := 0 to arr.Count - 1 do
          begin
            item := arr.O[i];
            if item = nil then
              Continue;
            FIds.Add(IntToStr(item.I['id']));
            lstQueue.Items.Add('#' + IntToStr(item.I['id']) + '  ' + item.S['title'] +
              '  —  ' + item.S['source']);
          end;
    finally
      wrap.Free;
    end;
    if lstQueue.Items.Count = 0 then
      lstQueue.Items.Add(L('（当前没有待审核提交）', '(No pending submissions)'));
  finally
    lstQueue.Items.EndUpdate;
  end;
  AppendLog(L('队列已刷新：待审核 ', 'Queue refreshed: pending ') + IntToStr(r.Pending));
  Result := True;
end;

function TfrmWikiReview.ShowDetail(Id: Integer): Boolean;
var
  d: TWIKISubmissionDetail;
  meta: string;
begin
  Result := False;
  d := FFacade.GetSubmission(Id);
  if not d.Ok then
    begin
      AppendLog(L('读取提交失败：', 'Load failed: ') + d.ErrorCode + ': ' + d.ErrorMessage);
      SetStatus(L('读取提交失败：', 'Load failed: ') + d.ErrorMessage);
      Exit;
    end;
  FCurrentId := d.Id;
  lblTitle2.Caption := d.Title.Text;
  meta := L('提交 #', 'Submission #') + IntToStr(d.Id) + ' · ' +
    L('状态 ', 'Status ') + d.Status.Text + ' · ' +
    L('来源 ', 'Source ') + d.Source.Text + ' · ' +
    L('作者 ', 'Author ') + d.Author.Text + ' · ' +
    L('分类 ', 'Category ') + d.Category.Text + ' · ' + d.CreatedAt.Text;
  if d.Tags <> '' then
    meta := meta + ' · ' + L('标签 ', 'Tags ') + d.Tags.Text;
  if d.Url <> '' then
    meta := meta + ' · ' + d.Url.Text;
  lblMeta.Caption := meta;
  memPreview.Text := d.Content.Text;
  AppendLog(L('已载入提交 #', 'Loaded submission #') + IntToStr(d.Id));
  SetStatus(L('已载入提交 #', 'Loaded submission #') + IntToStr(d.Id) +
    L('：', ': ') + d.Title.Text);
  Result := True;
end;

function TfrmWikiReview.DoReview(const Action: string): Boolean;
var
  r: TWIKIReviewResult;
begin
  Result := False;
  if FCurrentId <= 0 then
    begin
      SetStatus(L('请先在左侧选择一条待审核提交', 'Choose a pending submission on the left first'));
      Exit;
    end;
  r := FFacade.Review(FCurrentId, Action, Trim(edtReviewer.Text), Trim(edtNote.Text));
  FLastOk := r.Ok;
  FLastAction := Action;
  if not r.Ok then
    begin
      AppendLog(L('审核失败：', 'Review failed: ') + r.ErrorCode + ': ' + r.ErrorMessage);
      SetStatus(L('审核失败：', 'Review failed: ') + r.ErrorMessage);
      Exit;
    end;
  FLastSummary := r.Summary.Text;
  if Action = 'approve' then
    begin
      AppendLog(L('已批准入库：提交 #', 'Approved: submission #') + IntToStr(FCurrentId));
      SetStatus(L('已批准入库：提交 #', 'Approved: submission #') + IntToStr(FCurrentId));
    end
  else
    begin
      AppendLog(L('已驳回：提交 #', 'Rejected: submission #') + IntToStr(FCurrentId));
      SetStatus(L('已驳回：提交 #', 'Rejected: submission #') + IntToStr(FCurrentId));
    end;
  Result := True;
end;

procedure TfrmWikiReview.btnRefreshClick(Sender: TObject);
begin
  if RefreshQueue then
    begin
      if FIds.Count > 0 then
        begin
          lstQueue.ItemIndex := 0;
          ShowDetail(StrToIntDef(FIds[0], 0));
        end;
    end;
end;

procedure TfrmWikiReview.lstQueueClick(Sender: TObject);
begin
  if (lstQueue.ItemIndex >= 0) and (lstQueue.ItemIndex < FIds.Count) then
    ShowDetail(StrToIntDef(FIds[lstQueue.ItemIndex], 0));
end;

procedure TfrmWikiReview.btnApproveClick(Sender: TObject);
begin
  if DoReview('approve') then
    begin
      RefreshQueue;
      if FIds.Count = 0 then
        begin
          lblTitle2.Caption := L('（队列已清空）', '(Queue is empty)');
          lblMeta.Caption := L('待审核队列里暂时没有提交', 'There are no pending submissions');
          memPreview.Text := '';
          FCurrentId := 0;
        end
      else
        begin
          lstQueue.ItemIndex := 0;
          ShowDetail(StrToIntDef(FIds[0], 0));
        end;
    end;
end;

procedure TfrmWikiReview.btnRejectClick(Sender: TObject);
begin
  if DoReview('reject') then
    begin
      RefreshQueue;
      if FIds.Count = 0 then
        begin
          lblTitle2.Caption := L('（队列已清空）', '(Queue is empty)');
          lblMeta.Caption := L('待审核队列里暂时没有提交', 'There are no pending submissions');
          memPreview.Text := '';
          FCurrentId := 0;
        end
      else
        begin
          lstQueue.ItemIndex := 0;
          ShowDetail(StrToIntDef(FIds[0], 0));
        end;
    end;
end;

procedure TfrmWikiReview.FormCreate(Sender: TObject);
begin
  FAuto := HasCmd('auto');
  FIds := TStringList.Create;
  FLog := TStringList.Create;
  FCurrentId := 0;
  FLastOk := False;
  FLastSummary := '';
  FLastAction := 'none';
  UiLoadLang('review', FLang);
  FBase := CmdValue('base', '');
  FJsonPath := CmdValue('json', CapSideFile('result.json'));
  FLogPath := CmdValue('log', CapSideFile('run.log'));
  FShotPath := CmdValue('shot', CapSideFile('screen.png'));
  ApplyLanguage;
  if CmdValue('reviewer', '') <> '' then
    edtReviewer.Text := CmdValue('reviewer', '');
  if CmdValue('note', '') <> '' then
    edtNote.Text := CmdValue('note', '');
  if FBase = '' then
    FBase := ExtractFileDir(ExtractFileDir(ParamStr(0)));
  FFacade := TWIKIFacade.Create(FBase, WIKI_DEFAULT_ENDPOINT, True);
  AppendLog(L('zWiki Review 已启动；服务端点 ipc:wiki',
    'zWiki Review started; service endpoint ipc:wiki'));
  if FAuto then
    begin
      tmrAuto.Enabled := True;
      SetStatus(L('自动模式：连接 zWiki-LF…', 'Auto mode: connecting to zWiki-LF…'));
    end
  else
    SetStatus(L('就绪：刷新队列后选择一条提交',
      'Ready · refresh the queue and choose a submission'));
end;

procedure TfrmWikiReview.FormDestroy(Sender: TObject);
begin
  if FFacade <> nil then
    FFacade.Free;
  if FLog <> nil then
    FLog.Free;
  if FIds <> nil then
    FIds.Free;
end;

function TfrmWikiReview.RunAuto: Boolean;
var
  wantId, i: Integer;
  action: string;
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
  if not RefreshQueue then
    Exit;
  wantId := CmdInt('id', 0);
  i := 0;
  if wantId > 0 then
    begin
      i := FIds.IndexOf(IntToStr(wantId));
      if i < 0 then
        i := 0;
    end;
  if FIds.Count = 0 then
    begin
      SetStatus(L('待审核队列为空：没有可显示的提交', 'Pending queue is empty: nothing to show'));
      FLastOk := True;
      Result := True;
      Exit;
    end;
  lstQueue.ItemIndex := i;
  if not ShowDetail(StrToIntDef(FIds[i], 0)) then
    Exit;
  FLastOk := True;
  FLastSummary := 'review item #' + IntToStr(FCurrentId) + ' loaded';
  action := LowerCase(CmdValue('action', 'none'));
  if (action = 'approve') or (action = 'reject') then
    begin
      Application.ProcessMessages;
      Sleep(350);
      Application.ProcessMessages;
      SaveEvidence(True);
      DoReview(action);
      RefreshQueue;
      lblStatus.Update;
      AppendLog('DEMO_OK');
      Exit(True);
    end;
  SetStatus(L('完成：已载入待审核提交 #', 'Done: loaded pending submission #') +
    IntToStr(FCurrentId));
  AppendLog('DEMO_OK');
  Result := True;
end;

procedure TfrmWikiReview.tmrAutoTimer(Sender: TObject);
var
  ok: Boolean;
  action: string;
begin
  tmrAuto.Enabled := False;
  ok := RunAuto;
  action := LowerCase(CmdValue('action', 'none'));
  if (action <> 'approve') and (action <> 'reject') then
    begin
      Application.ProcessMessages;
      Sleep(400);
      Application.ProcessMessages;
      SaveEvidence(ok);
    end
  else
    SaveEvidence(ok);
  Close;
end;

procedure TfrmWikiReview.SaveEvidence(ok: Boolean);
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
  json := '{"ok":' + BoolToStr(ok and FLastOk, True) +
    ',"submission_id":' + IntToStr(FCurrentId) +
    ',"action":"' + FLastAction + '"' +
    ',"lang":"' + FLang + '"' +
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