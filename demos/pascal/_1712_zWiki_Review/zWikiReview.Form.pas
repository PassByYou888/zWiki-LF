unit zWikiReview.Form;
{ ============================================================================
  zWikiReview.Form - review queue workbench for external submissions.

  Left: pending submission list (wiki.submissions).  Right: rendered source
  text of the selected submission (wiki.submission) with reviewer / note and
  approve / reject buttons (wiki.review).

  --auto mode:
    _1712_zWiki_Review.exe --auto [--id=N] [--action=approve|reject|none]
                           --base=<repo> --json=<result.json> --log=<run.log> --shot=<screen.png>
  ============================================================================ }
{$mode delphi}{$H+}
{$CODEPAGE UTF8}

interface

uses
  SysUtils, Classes, Controls, Forms, StdCtrls, ExtCtrls, Graphics, Dialogs, Windows,
  Z.Core, Z.PascalStrings, Z.UPascalStrings, Z.Json,
  Wiki.Types, Wiki.Json, Wiki.Facade, WikiDemo.Kit;

type
  TfrmWikiReview = class(TForm)
    pnlHeader: TPanel;
    lblTitle: TLabel;
    lblSub: TLabel;
    pnlBody: TPanel;
    btnRefresh: TButton;
    lblCounts: TLabel;
    lstQueue: TListBox;
    lblTitle2: TLabel;
    lblMeta: TLabel;
    memPreview: TMemo;
    lblReviewer: TLabel;
    edtReviewer: TEdit;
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
    procedure tmrAutoTimer(Sender: TObject);
  private
    FFacade: TWIKIFacade;
    FAuto: Boolean;
    FIds: TStringList;
    FLog: TStringList;
    FBase: string;
    FJsonPath, FLogPath, FShotPath: string;
    FCurrentId: Integer;
    FLastOk: Boolean;
    FLastSummary: string;
    FLastAction: string;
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
      AppendLog('刷新队列失败：' + r.ErrorCode + ': ' + r.ErrorMessage);
      SetStatus('刷新队列失败：' + r.ErrorMessage);
      Exit;
    end;
  lblCounts.Caption := '待审核 ' + IntToStr(r.Pending) + ' · 已批准 ' + IntToStr(r.Approved) +
    ' · 已驳回 ' + IntToStr(r.Rejected);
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
      lstQueue.Items.Add('（当前没有待审核提交）');
  finally
    lstQueue.Items.EndUpdate;
  end;
  AppendLog('队列：' + r.Summary);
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
      AppendLog('读取提交失败：' + d.ErrorCode + ': ' + d.ErrorMessage);
      SetStatus('读取提交失败：' + d.ErrorMessage);
      Exit;
    end;
  FCurrentId := d.Id;
  lblTitle2.Caption := d.Title.Text;
  meta := '提交 #' + IntToStr(d.Id) + ' · 状态 ' + d.Status.Text + ' · 来源 ' + d.Source.Text +
    ' · 作者 ' + d.Author.Text + ' · 分类 ' + d.Category.Text + ' · ' + d.CreatedAt.Text;
  if d.Tags <> '' then
    meta := meta + ' · 标签 ' + d.Tags.Text;
  if d.Url <> '' then
    meta := meta + ' · ' + d.Url.Text;
  lblMeta.Caption := meta;
  memPreview.Text := d.Content.Text;
  AppendLog('详情：' + d.Summary);
  SetStatus('已载入提交 #' + IntToStr(d.Id) + '：' + d.Title.Text);
  Result := True;
end;

function TfrmWikiReview.DoReview(const Action: string): Boolean;
var
  r: TWIKIReviewResult;
begin
  Result := False;
  if FCurrentId <= 0 then
    begin
      SetStatus('请先在左侧选择一条待审核提交');
      Exit;
    end;
  r := FFacade.Review(FCurrentId, Action, Trim(edtReviewer.Text), Trim(edtNote.Text));
  FLastOk := r.Ok;
  FLastAction := Action;
  if not r.Ok then
    begin
      AppendLog('审核失败：' + r.ErrorCode + ': ' + r.ErrorMessage);
      SetStatus('审核失败：' + r.ErrorMessage);
      Exit;
    end;
  FLastSummary := r.Summary.Text;
  AppendLog('审核：' + r.Summary);
  SetStatus('已' + r.Summary.Text);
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
          lblTitle2.Caption := '（队列已清空）';
          lblMeta.Caption := '待审核队列里暂时没有提交';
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
          lblTitle2.Caption := '（队列已清空）';
          lblMeta.Caption := '待审核队列里暂时没有提交';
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
  FBase := CmdValue('base', '');
  FJsonPath := CmdValue('json', CapSideFile('result.json'));
  FLogPath := CmdValue('log', CapSideFile('run.log'));
  FShotPath := CmdValue('shot', CapSideFile('screen.png'));
  if FBase = '' then
    FBase := ExtractFileDir(ExtractFileDir(ParamStr(0)));
  if CmdValue('reviewer', '') <> '' then
    edtReviewer.Text := CmdValue('reviewer', '');
  if CmdValue('note', '') <> '' then
    edtNote.Text := CmdValue('note', '');
  FFacade := TWIKIFacade.Create(FBase, WIKI_DEFAULT_ENDPOINT, True);
  AppendLog('zWiki-LF Review 已启动；服务端点 ipc:wiki');
  if FAuto then
    begin
      tmrAuto.Enabled := True;
      SetStatus('自动模式：连接 zWiki-LF…');
    end
  else
    SetStatus('就绪：刷新队列后选择一条提交');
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
  SetStatus('连接 zWiki-LF 服务…');
  if not FFacade.EnsureService then
    begin
      AppendLog('服务不可用：' + FFacade.LastMessage.Text);
      SetStatus('失败：服务不可用');
      Exit;
    end;
  AppendLog('服务：' + FFacade.Info.Summary);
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
      SetStatus('待审核队列为空：没有可显示的提交');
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
      // capture the loaded review state first, then perform the action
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
  SetStatus('完成：已载入待审核提交 #' + IntToStr(FCurrentId));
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
      AppendLog('截图：' + FShotPath + ' [' + detail + ']')
    else
      AppendLog('截图失败：' + detail);
  except
    on e: Exception do
      AppendLog('截图异常：' + e.Message);
  end;
  json := '{"ok":' + BoolToStr(ok and FLastOk, True) +
    ',"submission_id":' + IntToStr(FCurrentId) +
    ',"action":"' + FLastAction + '"' +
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