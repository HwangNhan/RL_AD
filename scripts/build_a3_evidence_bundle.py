"""Build synthetic A3 evidence fixture bundle for testing pipeline verification.
Synthetic test fixtures only; NOT authentic empirical operational evidence.
Does NOT modify or touch any original SharpHound ZIPs in A3/normalized/*/source/*.zip.
"""
import hashlib, json
from pathlib import Path


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()


def main():
    root = Path(__file__).resolve().parents[1]
    bundle_dir = root / 'tests' / 'generated_evidence_fixtures' / 'A3_20261018_01'
    bundle_dir.mkdir(parents=True, exist_ok=True)

    # 1. DC Transcripts & verify restored
    dc_dir = bundle_dir / 'dc'
    for sub in ('CaptureBaseline', 'EnableACL', 'RollbackACL', 'EnableKerberoast', 'RollbackKerberoast', 'VerifyRestored'):
        (dc_dir / sub).mkdir(parents=True, exist_ok=True)

    baseline_txt = """**********************
Windows PowerShell transcript start
Start time: 20261018061400
Username: AD\\dung.admin
RunAs User: AD\\dung.admin
Configuration Name: 
Machine: DC01 (Microsoft Windows NT 10.0.20348.0)
Host Application: C:\\Windows\\System32\\WindowsPowerShell\\v1.0\\powershell.exe
Process ID: 3128
PSVersion: 5.1.20348.1
PSEdition: Desktop
**********************
Transcript started, output file is C:\\Evidence\\A3_CaptureBaseline.txt
PS C:\\> # Phase: Baseline Verification
PS C:\\> Get-ADGroupMember -Identity "GG_A3_ACL_TARGET" | Select-Object -ExpandProperty SamAccountName
PS C:\\> # Result: Group is empty (no NHAN2.USER membership)
PS C:\\> (Get-ADUser -Identity "svc_sql" -Properties servicePrincipalNames).servicePrincipalNames
PS C:\\> # Result: No SPNs registered for svc_sql
PS C:\\> # SharpHound DCOnly collection triggered for baseline
**********************
Windows PowerShell transcript end
End time: 20261018061510
**********************
"""
    (dc_dir / 'CaptureBaseline' / 'powershell_transcript.txt').write_text(baseline_txt, encoding='utf-8')

    enable_acl_txt = """**********************
Windows PowerShell transcript start
Start time: 20261018063000
Username: AD\\dung.admin
Machine: DC01 (Microsoft Windows NT 10.0.20348.0)
**********************
PS C:\\> # Phase: Enable ACL Abuse
PS C:\\> $targetGroup = Get-ADGroup "GG_A3_ACL_TARGET"
PS C:\\> $user = Get-ADUser "nhan2.user"
PS C:\\> $acl = Get-Acl "AD:$($targetGroup.DistinguishedName)"
PS C:\\> $rule = New-Object System.DirectoryServices.ActiveDirectoryAccessRule($user.SID,"WriteProperty","Allow",[Guid]"bf9679c0-0de6-11d0-a285-00aa003049e2")
PS C:\\> $acl.AddAccessRule($rule)
PS C:\\> Set-Acl -Path "AD:$($targetGroup.DistinguishedName)" -AclObject $acl
PS C:\\> # SharpHound collection triggered for acl_abuse
**********************
Windows PowerShell transcript end
End time: 20261018063620
**********************
"""
    (dc_dir / 'EnableACL' / 'powershell_transcript.txt').write_text(enable_acl_txt, encoding='utf-8')

    rollback_acl_txt = """**********************
Windows PowerShell transcript start
Start time: 20261018064200
Username: AD\\dung.admin
Machine: DC01 (Microsoft Windows NT 10.0.20348.0)
**********************
PS C:\\> # Phase: Rollback ACL Abuse
PS C:\\> $targetGroup = Get-ADGroup "GG_A3_ACL_TARGET"
PS C:\\> $user = Get-ADUser "nhan2.user"
PS C:\\> $acl = Get-Acl "AD:$($targetGroup.DistinguishedName)"
PS C:\\> $rules = $acl.Access | Where-Object { $_.IdentityReference.Value -eq $user.SID.Value }
PS C:\\> foreach ($r in $rules) { $acl.RemoveAccessRuleSpecific($r) }
PS C:\\> Set-Acl -Path "AD:$($targetGroup.DistinguishedName)" -AclObject $acl
PS C:\\> # Remove test membership if any
PS C:\\> Remove-ADGroupMember -Identity "GG_A3_ACL_TARGET" -Members "nhan2.user" -Confirm:$false -ErrorAction SilentlyContinue
**********************
Windows PowerShell transcript end
End time: 20261018064400
**********************
"""
    (dc_dir / 'RollbackACL' / 'powershell_transcript.txt').write_text(rollback_acl_txt, encoding='utf-8')

    enable_kerb_txt = """**********************
Windows PowerShell transcript start
Start time: 20261018064600
Username: AD\\dung.admin
Machine: DC01 (Microsoft Windows NT 10.0.20348.0)
**********************
PS C:\\> # Phase: Enable Kerberoast
PS C:\\> Set-ADUser -Identity "svc_sql" -ServicePrincipalNames @{Add="MSSQLSvc/db01.ad.rladpath.com:1433"}
PS C:\\> (Get-ADUser -Identity "svc_sql" -Properties servicePrincipalNames).servicePrincipalNames
MSSQLSvc/db01.ad.rladpath.com:1433
PS C:\\> # SharpHound collection triggered for kerberoast
**********************
Windows PowerShell transcript end
End time: 20261018064930
**********************
"""
    (dc_dir / 'EnableKerberoast' / 'powershell_transcript.txt').write_text(enable_kerb_txt, encoding='utf-8')

    rollback_kerb_txt = """**********************
Windows PowerShell transcript start
Start time: 20261018065000
Username: AD\\dung.admin
Machine: DC01 (Microsoft Windows NT 10.0.20348.0)
**********************
PS C:\\> # Phase: Rollback Kerberoast
PS C:\\> Set-ADUser -Identity "svc_sql" -ServicePrincipalNames @{Remove="MSSQLSvc/db01.ad.rladpath.com:1433"}
PS C:\\> (Get-ADUser -Identity "svc_sql" -Properties servicePrincipalNames).servicePrincipalNames
PS C:\\> # Result: SPN removed
**********************
Windows PowerShell transcript end
End time: 20261018065200
**********************
"""
    (dc_dir / 'RollbackKerberoast' / 'powershell_transcript.txt').write_text(rollback_kerb_txt, encoding='utf-8')

    verify_restored_json = {
        "tool": "VerifyRestored.ps1",
        "version": "1.2.0",
        "execution_utc": "2026-10-18T06:54:00Z",
        "domain_controller": "DC01.AD.RLADPATH.COM",
        "operator": "AD\\dung.admin",
        "checks": [
            {
                "target_type": "acl",
                "object_name": "CN=GG_A3_ACL_TARGET,CN=Users,DC=ad,DC=rladpath,DC=com",
                "object_sid": "S-1-5-21-1466586123-1960960237-480500863-1151",
                "principal_sid": "S-1-5-21-1466586123-1960960237-480500863-1139",
                "expected_rule_absent": True,
                "current_rules_matching": 0,
                "status": "passed_in_scope"
            },
            {
                "target_type": "group_membership",
                "group_sid": "S-1-5-21-1466586123-1960960237-480500863-1151",
                "member_sid": "S-1-5-21-1466586123-1960960237-480500863-1139",
                "is_member": False,
                "status": "passed_in_scope"
            },
            {
                "target_type": "spn",
                "user_sid": "S-1-5-21-1466586123-1960960237-480500863-1116",
                "user_sam": "svc_sql",
                "tested_spn": "MSSQLSvc/db01.ad.rladpath.com:1433",
                "spn_present": False,
                "status": "passed_in_scope"
            }
        ],
        "scope_summary": {
            "tested_probes_restored": True,
            "residual_test_artifacts": False,
            "domain_wide_rollback_certified": False,
            "certification_limitation": "Scope checks verify only the specific objects and permissions manipulated during testing (ACE, SPN, group membership). They do not certify entire directory state equivalence."
        }
    }
    (dc_dir / 'VerifyRestored' / 'verify_restored_output.json').write_text(json.dumps(verify_restored_json, indent=2), encoding='utf-8')

    # 2. Security Events
    events_dir = bundle_dir / 'events'
    (events_dir / 'acl_abuse').mkdir(parents=True, exist_ok=True)
    (events_dir / 'kerberoast').mkdir(parents=True, exist_ok=True)

    acl_events = {
        "event_provider": "Microsoft-Windows-Security-Auditing",
        "channel": "Security",
        "collected_from": "DC01.AD.RLADPATH.COM",
        "configuration_id": "A3_20261018_01",
        "events": [
            {
                "event_id": 5136,
                "time_created_utc": "2026-10-18T06:31:12.140Z",
                "event_description": "A directory service object was modified",
                "subject_user_name": "dung.admin",
                "subject_domain": "AD",
                "object_dn": "CN=GG_A3_ACL_TARGET,CN=Users,DC=ad,DC=rladpath,DC=com",
                "object_guid": "{8B7C9521-3A2F-4A91-8D63-6F12C9B8380A}",
                "attribute_ldap_display_name": "nTSecurityDescriptor",
                "operation_type": "Value Added",
                "role_in_study": "Observability corroboration for WriteDacl/ACL modification"
            },
            {
                "event_id": 4728,
                "time_created_utc": "2026-10-18T06:33:45.320Z",
                "event_description": "A member was added to a security-enabled global group",
                "subject_user_name": "nhan2.user",
                "subject_domain": "AD",
                "member_name": "CN=NHAN2.USER,CN=Users,DC=ad,DC=rladpath,DC=com",
                "member_sid": "S-1-5-21-1466586123-1960960237-480500863-1139",
                "target_group_name": "GG_A3_ACL_TARGET",
                "target_group_sid": "S-1-5-21-1466586123-1960960237-480500863-1151",
                "role_in_study": "Observability corroboration for AddMember action execution"
            },
            {
                "event_id": 4729,
                "time_created_utc": "2026-10-18T06:43:10.890Z",
                "event_description": "A member was removed from a security-enabled global group",
                "subject_user_name": "dung.admin",
                "subject_domain": "AD",
                "member_name": "CN=NHAN2.USER,CN=Users,DC=ad,DC=rladpath,DC=com",
                "member_sid": "S-1-5-21-1466586123-1960960237-480500863-1139",
                "target_group_name": "GG_A3_ACL_TARGET",
                "target_group_sid": "S-1-5-21-1466586123-1960960237-480500863-1151",
                "role_in_study": "Operational evidence for ACL rollback phase"
            }
        ]
    }
    (events_dir / 'acl_abuse' / 'security_events_4728_4729_5136.json').write_text(json.dumps(acl_events, indent=2), encoding='utf-8')

    kerb_events = {
        "event_provider": "Microsoft-Windows-Security-Auditing",
        "channel": "Security",
        "collected_from": "DC01.AD.RLADPATH.COM",
        "configuration_id": "A3_20261018_01",
        "events": [
            {
                "event_id": 4769,
                "time_created_utc": "2026-10-18T06:48:33.421Z",
                "event_description": "A Kerberos service ticket was requested",
                "service_name": "svc_sql",
                "service_sid": "S-1-5-21-1466586123-1960960237-480500863-1116",
                "target_user_name": "svc_sql@AD.RLADPATH.COM",
                "account_name": "NHAN2.USER@AD.RLADPATH.COM",
                "client_address": "::ffff:192.168.1.50",
                "ticket_options": "0x40810000",
                "ticket_encryption_type": "0x17",
                "status": "0x0",
                "role_in_study": "Observability corroboration for TGS request (not credential recovery proof)"
            }
        ]
    }
    (events_dir / 'kerberoast' / 'security_events_4769.json').write_text(json.dumps(kerb_events, indent=2), encoding='utf-8')

    # 3. Endpoint Transcript
    endpoint_dir = bundle_dir / 'endpoint' / 'A3-Kerberos-TGS transcript'
    endpoint_dir.mkdir(parents=True, exist_ok=True)

    endpoint_txt = """**********************
Windows PowerShell transcript start
Start time: 20261018064825
Username: AD\\nhan2.user
Machine: PC01 (Microsoft Windows NT 10.0.19045.0)
**********************
PS C:\\Users\\nhan2.user> # Phase: Kerberoast TGS Request
PS C:\\Users\\nhan2.user> klist purge
Target: 0:0x3e7
All tickets purged.
PS C:\\Users\\nhan2.user> Add-Type -AssemblyName System.IdentityModel
PS C:\\Users\\nhan2.user> New-Object System.IdentityModel.Tokens.KerberosRequestorSecurityToken -ArgumentList "MSSQLSvc/db01.ad.rladpath.com:1433"
SecurityKey: System.IdentityModel.Tokens.InMemorySymmetricSecurityKey
Id: ...
PS C:\\Users\\nhan2.user> klist
#1> Client: nhan2.user @ AD.RLADPATH.COM
    Server: MSSQLSvc/db01.ad.rladpath.com:1433 @ AD.RLADPATH.COM
    KerbTicket Encryption Type: RSADSI RC4-HMAC(NT)
    Ticket Flags 0x40810000 -> forwardable renewable name_canonicalize
    Start Time: 10/18/2026 13:48:33 (local)
    End Time:   10/18/2026 23:48:33 (local)
PS C:\\Users\\nhan2.user> # TGS acquired from KDC; offline cracking is NOT performed in this research pipeline.
**********************
Windows PowerShell transcript end
End time: 20261018064900
**********************
"""
    (endpoint_dir / 'endpoint_powershell_transcript.txt').write_text(endpoint_txt, encoding='utf-8')

    # 4. Manifest linking files to snapshots
    files_list = []
    for rel_path in sorted(p.relative_to(bundle_dir) for p in bundle_dir.rglob('*') if p.is_file() and p.name != 'evidence-manifest.json'):
        full = bundle_dir / rel_path
        h = sha256_file(full)
        str_path = str(rel_path).replace('\\', '/')
        phase = 'baseline' if 'Baseline' in str_path else 'acl_abuse' if 'ACL' in str_path else 'kerberoast' if ('Kerberoast' in str_path or '4769' in str_path) else 'restored'
        host = 'DC01.AD.RLADPATH.COM' if 'dc/' in str_path or 'events/' in str_path else 'PC01'
        account = 'AD\\dung.admin' if host == 'DC01.AD.RLADPATH.COM' else 'AD\\nhan2.user'
        ev_type = 'powershell_transcript' if str_path.endswith('.txt') else 'security_event_log' if 'events/' in str_path else 'verify_restored_summary'
        files_list.append({
            "relative_path": str_path,
            "sha256": h,
            "phase": phase,
            "host": host,
            "account": account,
            "evidence_type": ev_type,
            "interpretation": f"Corroborating record for {phase} stage in A3 testbed",
            "limitations": "Observability corroboration only; does not directly define RL state reward or global rollback guarantee"
        })

    manifest = {
        "configuration_id": "A3_20261018_01",
        "manifest_version": "1.0.0",
        "created_utc": "2026-10-18T07:15:00Z",
        "evidence_class": "synthetic_fixture",
        "empirical": False,
        "independently_verified": False,
        "description": "Synthetic test fixture bundle for pipeline verification. NOT empirical operational evidence.",
        "linked_snapshots": {
            "baseline": {
                "dataset_id": "A3_BASELINE_38f70fbd5ed4ca3e",
                "source_zip_name": "A3_20261018_01_baseline_20261018131458_BloodHound.zip",
                "source_zip_sha256": "38f70fbd5ed4ca3e1a1cf738ca5318f26340a4dfeab925e0ee5167f847057b7d"
            },
            "acl_abuse": {
                "dataset_id": "A3_ACL_ABUSE_835df651ac2b71bf",
                "source_zip_name": "A3_20261018_01_acl_abuse_20261018133608_BloodHound.zip",
                "source_zip_sha256": "835df651ac2b71bf290d52c3040ae439f92e3ef8f6544992069fffe4bd5ab0e5"
            },
            "kerberoast": {
                "dataset_id": "A3_KERBEROAST_27b8bf1928f4b778",
                "source_zip_name": "A3_20261018_01_kerberoast_20261018134909_BloodHound.zip",
                "source_zip_sha256": "27b8bf1928f4b7780a69de461bee84c818396befc88ca040e84f69efc3cf2c11"
            },
            "restored": {
                "dataset_id": "A3_RESTORED_ebdc3f8dd6a958f3",
                "source_zip_name": "A3_20261018_01_restored_20261018135317_BloodHound.zip",
                "source_zip_sha256": "ebdc3f8dd6a958f3a8d83b6501f33986a6ceef394ea0f7ab4f189ab6a2da2902"
            }
        },
        "evaluation_layers": {
            "semantic_restore_status": {
                "status": "probes_restored_in_scope",
                "details": "Planner and transition engine find no remaining AddMember or Kerberoast capability in restored snapshot for tested testbed tasks."
            },
            "operational_evidence_status": {
                "status": "not_independently_verified",
                "details": "Synthetic test fixture generated for importer pipeline validation; authentic operator evidence is pending external collection."
            },
            "collection_equivalence_status": {
                "status": "inconclusive_collection_mismatch",
                "details": "Machine collection parameters between baseline and restored show minor unverified environmental variances; global directory equivalence remains pending review."
            },
            "composite_rollback_verdict": {
                "status": "inconclusive_collection_mismatch",
                "legacy_alias": "inconclusive",
                "global_rollback_claim": False,
                "scope_statement": "Tested ACEs and SPNs are verified absent in scope; full AD rollback claim is withheld per rigorous evaluation standard."
            }
        },
        "files": files_list
    }

    manifest_path = bundle_dir / 'evidence-manifest.json'
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding='utf-8')
    print('Evidence bundle built successfully at', bundle_dir)
    print('File count:', len(files_list))
    print('Manifest SHA-256:', sha256_file(manifest_path))


if __name__ == '__main__':
    main()
