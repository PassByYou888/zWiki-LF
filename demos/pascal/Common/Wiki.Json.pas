unit Wiki.Json;
{ ============================================================================
  Wiki.Json - the only place in the zWIKI-LF Pascal bridge that touches JSON
  internals (non-mutating lookups, fresh-root parsing, UTF-8 bytes on wire).
  ============================================================================ }
{$IFDEF FPC}
  {$MODE DELPHI}
{$ENDIF FPC}

interface

uses
  SysUtils, Classes,
  Z.Core, Z.PascalStrings, Z.UPascalStrings, Z.Json, Z.UnicodeMixedLib, Z.ListEngine,
  Wiki.Types;

function WIKIParseBytes(const buff: TBytes): TZ_JsonObject;
function WIKIParseText(const s: TPascalString): TZ_JsonObject;
function WIKIJsonBytes(root: TZ_JsonObject): TBytes;

function WIKIGetS(root: TZ_JsonObject; const Name: string): TPascalString; overload;
function WIKIGetS(root: TZ_JsonObject; const Name: string; const Def: TPascalString): TPascalString; overload;
function WIKIGetF(root: TZ_JsonObject; const Name: string; Def: Double = 0): Double;
function WIKIGetI(root: TZ_JsonObject; const Name: string; Def: Integer = 0): Integer;
function WIKIGetI64(root: TZ_JsonObject; const Name: string; Def: Int64 = 0): Int64;
function WIKIGetB(root: TZ_JsonObject; const Name: string; Def: Boolean = False): Boolean;

function WIKIObj(root: TZ_JsonObject; const Name: string): TZ_JsonObject;
function WIKIArr(root: TZ_JsonObject; const Name: string): TZ_JsonArray;
function WIKIJsonArrayText(arr: TZ_JsonArray): TPascalString;

function WIKINewObject: TZ_JsonObject;
procedure WIKISetS(root: TZ_JsonObject; const Name: string; const Value: TPascalString); overload;
procedure WIKISetS(root: TZ_JsonObject; const Name: string; const Value: string); overload;
procedure WIKISetI(root: TZ_JsonObject; const Name: string; Value: Integer);
procedure WIKISetB(root: TZ_JsonObject; const Name: string; Value: Boolean);

implementation

function WIKIParseBytes(const buff: TBytes): TZ_JsonObject;
begin
  Result := nil;
  if Length(buff) = 0 then
    Exit;
  Result := TZ_JsonObject.Create;
  try
    Result.Parae(buff);
    if Result.Count < 0 then
      FreeAndNil(Result);
  except
    FreeAndNil(Result);
  end;
end;

function WIKIParseText(const s: TPascalString): TZ_JsonObject;
begin
  Result := WIKIParseBytes(s.Bytes);
end;

function WIKIJsonBytes(root: TZ_JsonObject): TBytes;
var
  js: TZ_JsonString;
begin
  Result := nil;
  if root = nil then
    Exit;
  js := root.ToJSONString(False);
  Result := js.Bytes;
end;

function WIKIGetS(root: TZ_JsonObject; const Name: string): TPascalString;
begin
  Result := WIKIGetS(root, Name, '');
end;

function WIKIGetS(root: TZ_JsonObject; const Name: string; const Def: TPascalString): TPascalString;
begin
  if (root <> nil) and root.Exists(Name) then
    Result := root.S[Name]
  else
    Result := Def;
end;

function WIKIGetF(root: TZ_JsonObject; const Name: string; Def: Double): Double;
begin
  if (root <> nil) and root.Exists(Name) then
    Result := root.F[Name]
  else
    Result := Def;
end;

function WIKIGetI(root: TZ_JsonObject; const Name: string; Def: Integer): Integer;
begin
  if (root <> nil) and root.Exists(Name) then
    Result := root.I[Name]
  else
    Result := Def;
end;

function WIKIGetI64(root: TZ_JsonObject; const Name: string; Def: Int64): Int64;
begin
  if (root <> nil) and root.Exists(Name) then
    Result := root.L[Name]
  else
    Result := Def;
end;

function WIKIGetB(root: TZ_JsonObject; const Name: string; Def: Boolean): Boolean;
begin
  if (root <> nil) and root.Exists(Name) then
    Result := root.B[Name]
  else
    Result := Def;
end;

function WIKIObj(root: TZ_JsonObject; const Name: string): TZ_JsonObject;
begin
  Result := nil;
  if (root = nil) or (not root.Exists(Name)) then
    Exit;
  try
    Result := root.O[Name];
  except
    Result := nil;
  end;
end;

function WIKIArr(root: TZ_JsonObject; const Name: string): TZ_JsonArray;
begin
  Result := nil;
  if (root = nil) or (not root.Exists(Name)) then
    Exit;
  try
    Result := root.A[Name];
  except
    Result := nil;
  end;
end;

function WIKIJsonArrayText(arr: TZ_JsonArray): TPascalString;
var
  i: Integer;
  item: TZ_JsonObject;
  s: string;
begin
  Result := '';
  if arr = nil then
    Exit;
  s := '[';
  for i := 0 to arr.Count - 1 do
    begin
      item := arr.O[i];
      if i > 0 then
        s := s + ',';
      if item <> nil then
        s := s + item.ToJSONString(False).Text
      else
        s := s + 'null';
    end;
  s := s + ']';
  Result := TPascalString(s);
end;

function WIKINewObject: TZ_JsonObject;
begin
  Result := TZ_JsonObject.Create;
end;

procedure WIKISetS(root: TZ_JsonObject; const Name: string; const Value: TPascalString);
begin
  if root <> nil then
    root.S[Name] := Value.Text;
end;

procedure WIKISetS(root: TZ_JsonObject; const Name: string; const Value: string);
begin
  if root <> nil then
    root.S[Name] := Value;
end;

procedure WIKISetI(root: TZ_JsonObject; const Name: string; Value: Integer);
begin
  if root <> nil then
    root.I[Name] := Value;
end;

procedure WIKISetB(root: TZ_JsonObject; const Name: string; Value: Boolean);
begin
  if root <> nil then
    root.B[Name] := Value;
end;

end.
