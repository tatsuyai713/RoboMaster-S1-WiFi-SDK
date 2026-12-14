<dji><attribute><creation_date>2026/12/15</creation_date><sign>6aee8fa26b774db0</sign><modify_time>12/15/2026 01:41:21 AM</modify_time><guid>13cf683343578d7266cdfd2553cb4fdf</guid><creator>Anonymous</creator><firmware_version_dependency>00.00.0000</firmware_version_dependency><title>EnableADB</title><code_type>python</code_type><app_min_version></app_min_version><app_max_version></app_max_version></attribute><audio-list /><code><python_code><![CDATA[def root_me(module):
 __import__=rm_define.__dict__['__builtins__']['__import__']
 return __import__(module,globals(),locals(),[],0)
builtins=root_me('builtins')
sub=root_me('sub'+'process')
proc=sub.Popen('/system/bin/adb_en.sh',shell=True,executable='/system/bin/sh',stdout=sub.PIPE,stderr=sub.PIPE)
]]></python_code><scratch_description><![CDATA[]]></scratch_description></code></dji>
