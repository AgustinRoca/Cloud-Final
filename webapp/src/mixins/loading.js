import axios from 'axios'

// Shared by the forms: shows a spinner while a request is in flight and reports failed requests. The axios
// interceptors are global, so each form removes its own when it goes away; otherwise every visit to a form added
// another pair that kept running for the forms already gone
export default {
    data: () => ({
        refCount: 0,
        isLoading: false,
    }),
    methods: {
        setLoading(isLoading) {
            if (isLoading) {
                this.refCount++;
                this.isLoading = true;
            } else if (this.refCount > 0) {
                this.refCount--;
                this.isLoading = (this.refCount > 0);
            }
        },
        showError(e) {
            console.log(e)
            const data = e.response && e.response.data
            alert((data && data.message) || 'Error')
        },
    },
    created() {
        this.requestInterceptor = axios.interceptors.request.use((config) => {
            this.setLoading(true);
            return config;
        }, (error) => {
            this.setLoading(false);
            return Promise.reject(error);
        });

        this.responseInterceptor = axios.interceptors.response.use((response) => {
            this.setLoading(false);
            return response;
        }, (error) => {
            this.setLoading(false);
            return Promise.reject(error);
        });
    },
    beforeUnmount() {
        axios.interceptors.request.eject(this.requestInterceptor)
        axios.interceptors.response.eject(this.responseInterceptor)
    },
}
