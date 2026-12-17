# Bash completion for vfetch.
# Source this file or install it as:
#   ~/.local/share/bash-completion/completions/vfetch

_vfetch_completions() {
    local cur prev words cword
    if declare -F _init_completion >/dev/null 2>&1; then
        _init_completion || return
    else
        COMPREPLY=()
        cur="${COMP_WORDS[COMP_CWORD]}"
        prev="${COMP_WORDS[COMP_CWORD-1]}"
        words=("${COMP_WORDS[@]}")
        cword=$COMP_CWORD
    fi

    local commands="download dl setup status auth config history help"
    local global_opts="-h --help --version"
    local browsers="brave firefox chromium chrome vivaldi edge"
    local formats="mp4 webm best"
    local resolutions="best 2160 1440 1080 720 480 360"

    if [[ $cword -eq 1 ]]; then
        COMPREPLY=( $(compgen -W "${commands} ${global_opts}" -- "$cur") )
        return
    fi

    local cmd="${words[1]}"
    case "$cmd" in
        download|dl)
            case "$prev" in
                -o|--output-dir)
                    COMPREPLY=( $(compgen -d -- "$cur") )
                    ;;
                -f|--format)
                    COMPREPLY=( $(compgen -W "${formats}" -- "$cur") )
                    ;;
                -r|--resolution)
                    COMPREPLY=( $(compgen -W "${resolutions}" -- "$cur") )
                    ;;
                --cookies|-i|--batch-file)
                    COMPREPLY=( $(compgen -f -- "$cur") )
                    ;;
                *)
                    COMPREPLY=( $(compgen -W "-o --output-dir -f --format -r --resolution --subs --thumbnail --playlist --no-playlist --cookies -i --batch-file -h --help" -- "$cur") )
                    ;;
            esac
            ;;
        setup)
            case "$prev" in
                --browser)
                    COMPREPLY=( $(compgen -W "${browsers}" -- "$cur") )
                    ;;
                --profile)
                    COMPREPLY=( $(compgen -W "Default" -- "$cur") )
                    ;;
                --cookies-file)
                    COMPREPLY=( $(compgen -f -- "$cur") )
                    ;;
                *)
                    COMPREPLY=( $(compgen -W "--browser --profile --cookies-file -h --help" -- "$cur") )
                    ;;
            esac
            ;;
        status)
            COMPREPLY=( $(compgen -W "-h --help" -- "$cur") )
            ;;
        auth)
            if [[ $cword -eq 2 ]]; then
                COMPREPLY=( $(compgen -W "show browsers list browser use use-browser setup-browser import import-cookies check clear -h --help" -- "$cur") )
                return
            fi
            local sub="${words[2]}"
            case "$sub" in
                browser|use|use-browser|setup-browser)
                    if [[ $cword -eq 3 ]]; then
                        COMPREPLY=( $(compgen -W "${browsers}" -- "$cur") )
                    elif [[ $cword -eq 4 ]]; then
                        COMPREPLY=( $(compgen -W "Default Profile\ 1 Profile\ 2" -- "$cur") )
                    else
                        COMPREPLY=()
                    fi
                    ;;
                import|import-cookies)
                    COMPREPLY=( $(compgen -f -- "$cur") )
                    ;;
                check)
                    COMPREPLY=( $(compgen -W "-h --help" -- "$cur") )
                    ;;
                *)
                    COMPREPLY=( $(compgen -W "-h --help" -- "$cur") )
                    ;;
            esac
            ;;
        config)
            if [[ $cword -eq 2 ]]; then
                COMPREPLY=( $(compgen -W "show path set -h --help" -- "$cur") )
                return
            fi
            local csub="${words[2]}"
            case "$csub" in
                set)
                    case "$prev" in
                        --download-dir)
                            COMPREPLY=( $(compgen -d -- "$cur") )
                            ;;
                        --format)
                            COMPREPLY=( $(compgen -W "${formats}" -- "$cur") )
                            ;;
                        --max-resolution)
                            COMPREPLY=( $(compgen -W "${resolutions}" -- "$cur") )
                            ;;
                        *)
                            COMPREPLY=( $(compgen -W "--download-dir --format --max-resolution --embed-subtitles --no-embed-subtitles --embed-thumbnail --no-embed-thumbnail --download-playlist --no-download-playlist -h --help" -- "$cur") )
                            ;;
                    esac
                    ;;
                *)
                    COMPREPLY=( $(compgen -W "-h --help" -- "$cur") )
                    ;;
            esac
            ;;
        history)
            case "$prev" in
                -n|--limit)
                    COMPREPLY=( $(compgen -W "10 20 50 100" -- "$cur") )
                    ;;
                *)
                    COMPREPLY=( $(compgen -W "-n --limit --clear -h --help" -- "$cur") )
                    ;;
            esac
            ;;
        help)
            if [[ $cword -eq 2 ]]; then
                COMPREPLY=( $(compgen -W "cookies auth -h --help" -- "$cur") )
            else
                COMPREPLY=()
            fi
            ;;
        *)
            COMPREPLY=()
            ;;
    esac
}

complete -F _vfetch_completions vfetch
