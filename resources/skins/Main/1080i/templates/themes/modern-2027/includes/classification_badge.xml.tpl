<control type="button">
    <visible>String.IsEmpty({{ source }}(unavailable)) + !String.IsEmpty({{ source }}(content.rating))</visible>
    <enable>false</enable>
    <posy>{{ vscale(2) }}</posy>
    <width min="32" max="200">auto</width><height>{{ vscale(30) }}</height>
    <font>font20</font><align>center</align><aligny>top</aligny><textoffsety>{{ vscale(-2) }}</textoffsety><textoffsetx>10</textoffsetx>
    <disabledcolor>FFE2E2E2</disabledcolor><shadowcolor>00000000</shadowcolor>
    <texturefocus>-</texturefocus>
    <texturenofocus border="8" colordiffuse="E60A0F0D">script.plex/white-square-rounded.png</texturenofocus>
    <label>$INFO[{{ source }}(content.rating)]</label>
</control>
