<control type="grouplist" id="{{ id }}">
    <visible>Control.HasFocus({{ button_id }})</visible>
    <onleft>{{ button_id }}</onleft><onright>{{ onright }}</onright>
    <width>500</width><height>{{ attr.height|vscale }}</height>
    <orientation>horizontal</orientation><itemgap>0</itemgap>
    <control type="group">
        <width>10</width><height>{{ attr.height|vscale }}</height>
        <control type="button">
            <enable>false</enable>
            <posx>-62</posx><posy>{{ vscale(10) }}</posy>
            <width min="64" max="480">auto</width><height>{{ vscale(51) }}</height>
            <font>font10</font><textoffsetx>32</textoffsetx>
            <disabledcolor>00000000</disabledcolor><shadowcolor>00000000</shadowcolor>
            <texturefocus>-</texturefocus>
            <texturenofocus colordiffuse="33FFFFFF" border="10">script.plex/white-square-rounded.png</texturenofocus>
            <label>$ADDON[{{ core.addon_id }} 35060]</label>
        </control>
        <control type="image">
            <posx>-70</posx><width>70</width><height>{{ attr.height|vscale }}</height>
            <texture colordiffuse="{{ theme.buttons.focusColor }}">{{ attr.icon_path|default(theme.assets.buttons.base) }}settings{{ theme.assets.buttons.focusSuffix }}.png</texture>
        </control>
        <control type="label">
            <posx>-8</posx><width max="416">auto</width><height>{{ attr.height|vscale }}</height>
            <aligny>center</aligny><font>font10</font><textcolor>FFFFFFFF</textcolor><scroll>true</scroll>
            <label>$ADDON[{{ core.addon_id }} 35060]</label>
        </control>
    </control>
    <control type="label">
        <width max="416">auto</width><height>{{ attr.height|vscale }}</height><font>font10</font>
        <textcolor>00000000</textcolor><shadowcolor>00000000</shadowcolor><label>$ADDON[{{ core.addon_id }} 35060]</label>
    </control>
</control>
