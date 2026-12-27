<control type="grouplist">
    <visible>String.IsEmpty({{ source }}(unavailable)) + !String.IsEmpty({{ source }}(content.rating))</visible>
    <width>200</width>
    <height>{{ vscale(32) }}</height>
    <itemgap>0</itemgap>
    <orientation>horizontal</orientation>
    <control type="group">
        <width>20</width>
        <height>{{ vscale(32) }}</height>
        <control type="button">
            <enable>false</enable>
            <posy>{{ vscale(2) }}</posy>
            <width min="32" max="200">auto</width><height>{{ vscale(30) }}</height>
            <font>font20</font><align>center</align><aligny>top</aligny><textoffsety>{{ vscale(-2) }}</textoffsety><textoffsetx>10</textoffsetx>
            <disabledcolor>00000000</disabledcolor><shadowcolor>00000000</shadowcolor>
            <texturefocus>-</texturefocus>
            <texturenofocus border="12" colordiffuse="$INFO[Window(10000).Property(script.plex.menu.chip)]">script.plex/menu/row-focus-10.png</texturenofocus>
            <label>$INFO[{{ source }}(content.rating)]</label>
        </control>
        <control type="button">
            <enable>false</enable>
            <posy>{{ vscale(2) }}</posy>
            <width min="32" max="200">auto</width><height>{{ vscale(30) }}</height>
            <font>font20</font><align>center</align><aligny>top</aligny><textoffsety>{{ vscale(-2) }}</textoffsety><textoffsetx>10</textoffsetx>
            <disabledcolor>FFE2E2E2</disabledcolor><shadowcolor>00000000</shadowcolor>
            <texturefocus>-</texturefocus>
            <texturenofocus border="12" colordiffuse="$INFO[Window(10000).Property(script.plex.menu.border)]">script.plex/menu/row-border-10.png</texturenofocus>
            <label>$INFO[{{ source }}(content.rating)]</label>
        </control>
    </control>
    <control type="label">
        <width min="12" max="180">auto</width>
        <height>{{ vscale(30) }}</height>
        <font>font20</font>
        <textcolor>00000000</textcolor>
        <shadowcolor>00000000</shadowcolor>
        <label>$INFO[{{ source }}(content.rating)]</label>
    </control>
</control>
