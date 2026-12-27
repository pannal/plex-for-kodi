{% extends "default.xml.tpl" %}
{% block backgroundcolor %}<backgroundcolor>0xff111111</backgroundcolor>{% endblock %}
{% block headers %}<defaultcontrol>100</defaultcontrol>{% endblock %}

{# No top-right hero-art box on anything in this chain - the poster/square grids and both list
   views (via library_posters.xml.tpl) plus Genres. Only Recommended's hub-focused item wants it,
   and script-plex-recommended.xml.tpl extends default.xml.tpl directly, so it is unaffected.
   Replaces the runtime no_hero_art property for these screens; see default_background.xml.tpl's
   own comment on the flag for the view-swap bug that made the property approach unreliable. #}
{% block background %}{% include "includes/default_background.xml.tpl" with suppress_hero_art=True %}{% endblock %}

{# header_middle_add is default.xml.tpl's hook, but the header block below fully replaces
   default.xml.tpl's header body (see {% block header %} immediately following) and never
   references header_middle_add - so overriding that block name here would be dead code,
   never rendered. Inlined directly into the real body instead (right after the audio-widget
   group, before filteropts_grouplist), same as script-plex-recommended.xml.tpl does. #}

{% block header %}
<control type="group" id="200">
    {% block header_animation %}<animation effect="slide" end="0,{{ vscale(-125) }}" time="200" tween="quadratic" easing="out" condition="[[Integer.IsGreater(Container(101).CurrentItem,6) + String.IsEmpty(Window.Property(content.filling))] | Integer.IsGreater(Window.Property(restore.item),6)] + !ControlGroup(200).HasFocus(0)">Conditional</animation>{% endblock %}
    {% block header_defaultcontrol %}{% endblock %}
    <posx>0</posx>
    <posy>0</posy>
    <width>1920</width>
    <height>{{ vscale(125) }}</height>
    <visible>!String.IsEmpty(Window.Property(initialized))</visible>
    {% block header_bg %}
    <control type="image">
        <animation effect="fade" start="0" end="100" time="200" tween="quadratic" easing="out" reversible="true">VisibleChange</animation>
        <visible>ControlGroup(200).HasFocus(0) + Integer.IsGreater(Container(101).CurrentItem,6)</visible>
        <posx>0</posx>
        <posy>0</posy>
        <width>1920</width>
        <height>{{ vscale(125) }}</height>
        <texture>script.plex/white-square.png</texture>
        <colordiffuse>C0000000</colordiffuse>
    </control>
    {% endblock %}

    {% include "includes/clock_and_wordmark.xml.tpl" %}
    {# declared after the time label, same as default.xml.tpl's own copy of this group, so the
       popout below paints over the clock instead of the other way round - was declared before it
       here, which put the clock on top of the popout's own art/track-info card. #}
    {% include "includes/header_audio_widget.xml.tpl" with audio_onleft=9001 %}
    {% with tab_ondown = 101 %}{% include "includes/section_tabs.xml.tpl" %}{% endwith %}
    {% block filteropts_grouplist %}
    <control type="grouplist"{% block filteropts_grouplist_attrs %} id="600"{% endblock %}>
        <visible>String.IsEmpty(Window.Property(hide.filteroptions))</visible>
        <visible>!Integer.IsGreater(Container(101).CurrentItem,{% block hide_filter_after_item %}6{% endblock %}) + !Integer.IsGreater(Window.Property(restore.item),{% block hide_filter_after_item %}6{% endblock %}) + String.IsEmpty(Window.Property(no.content)) + !String.IsEmpty(Window.Property(initialized))</visible>
        <animation effect="slide" time="200" end="0,{{ vscale(-115) }}" tween="quadratic" easing="out" condition="[Integer.IsGreater(Container(101).CurrentItem,{% block hide_filter_after_item %}6{% endblock %}) + String.IsEmpty(Window.Property(content.filling))] | Integer.IsGreater(Window.Property(restore.item),{% block hide_filter_after_item %}6{% endblock %})">Conditional</animation>
        {% block filteropts_animation %}
            <animation effect="fade" start="0" end="100" time="200" reversible="true">VisibleChange</animation>
        {% endblock %}
        <right>170</right>
        <posy>{{ vscale(125) }}</posy>
        <width>1000</width>
        <height>{{ vscale(65) }}</height>
        <align>right</align>
        <itemgap>30</itemgap>
        <orientation>horizontal</orientation>
        {% block header_filteropts_onleft_nocontent %}<onleft>9000</onleft>{% endblock %}
        <onright>300</onright>
        <ondown>101</ondown>
        {% block header_filteropts_onup %}<onup condition="Control.IsVisible(320)">320</onup><onup condition="Player.HasAudio + String.IsEmpty(Window(10000).Property(script.plex.theme_playing))">204</onup>{% endblock %}
        {% include "includes/filteropts_buttons.xml.tpl" with mode="base" %}
    </control>
    {% endblock filteropts_grouplist %}
</control>

{# The sidebar rail lives outside group 200 deliberately, mirroring script-plex-home.xml.tpl -
   group 200 slides off-screen on scroll (header_animation above), and nothing in the sidebar
   (including the user/server buttons) should move when that happens. #}
{% block header_sidebar %}{% include "includes/sidebar.xml.tpl" with sidebar_has_tabs=True %}{% endblock %}

{% block no_content %}
{# an empty library #}
{% include "includes/centered_message.xml.tpl" with message_visible="!String.IsEmpty(Window.Property(no.content))" & message_title=35132 & message_text=35133 %}

{% include "includes/centered_message.xml.tpl" with message_visible="!String.IsEmpty(Window.Property(no.content.filtered))" & message_title=32454 & message_text=32455 %}

{% endblock %}


{% endblock header %}