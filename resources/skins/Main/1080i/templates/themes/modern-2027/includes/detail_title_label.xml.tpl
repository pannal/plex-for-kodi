{# The title label shown over a detail screen's header when there is no clear logo; title_property is the window property holding the text. #}
<control type="label">
    <visible>String.IsEmpty(Window.Property(clear.logo))</visible>
    <posx>61</posx>
    <posy>0</posy>
    <width>722</width>
    <height>{{ vscale(162) }}</height>
    <font>font45_title</font>
    <align>left</align>
    <aligny>center</aligny>
    <!-- The clearlogo box exactly (722x162 at the same origin), title text centred in it and
         wrapped rather than scrolled - up to two lines of 45px fit (on request, 2026-09-20).
         center is the only vertical alignment a Kodi label honours; "bottom" is silently top,
         which is why the old 616x109/aligny=bottom box drew its text at the top edge. -->
    <wrapmultiline>true</wrapmultiline>
    <textcolor>FFFFFFFF</textcolor>
    <label>$INFO[Window.Property({{ title_property }})]</label>
</control>
